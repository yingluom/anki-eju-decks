#!/usr/bin/env python3
"""Build an EJU-only vocabulary deck from the complete configured past-paper corpus.

Candidate extraction precedes teaching-resource lookup. The frozen official
inventory retains audited OCR evidence; user past-paper transcriptions are
re-tokenized from a pinned commit. Neither JLPT levels nor resource availability
can select words. A release fails while any accepted candidate lacks material.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import uuid

from build_vocabulary import (ROOT, UPSTREAM_COMMIT, EXAM_COMMIT, FIELD_NAMES,
                              EXTRA_FIELDS, TeachingResources, collect_sources,
                              sources_html, write_json)
from corpus_inventory import build_inventory, merge_inventories, apply_reference_adjustments


def read_json(path):
    path = Path(path)
    if not path.exists() and path.with_suffix(path.suffix + '.gz').exists():
        path = path.with_suffix(path.suffix + '.gz')
    return json.loads(gzip.decompress(path.read_bytes()) if path.suffix == '.gz' else path.read_bytes())


def compressed_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
    destination = path.with_suffix(path.suffix + '.gz') if path.suffix != '.gz' else path
    destination.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    if path != destination:
        path.unlink(missing_ok=True)
    return destination


def write_csv(path, rows, columns=None):
    if columns is None:
        columns = list(rows[0])
    with Path(path).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(row.get(k), ensure_ascii=False, separators=(',', ':'))
                             if isinstance(row.get(k), (dict, list)) else row.get(k, '') for k in columns})


def native_id(lemma, reading):
    return str(uuid.uuid5(uuid.NAMESPACE_URL,
               f'https://github.com/yingluom/anki-eju-decks/word/{lemma}/{reading}'))


def group_for(count, rules):
    if count >= rules['priority_exam_count']: return '01 高频'
    if count >= rules['medium_exam_count']: return '02 中频'
    return '03 低频'


def merge_references(candidates):
    refs = {}
    for candidate in candidates:
        for ref in candidate['references']:
            key = (ref['source_id'], ref['locator'])
            if key not in refs: refs[key] = {**ref, 'count': 0}
            refs[key]['count'] += ref['count']
    return [refs[k] for k in sorted(refs)]


def native_fields(entry, audio):
    fields = dict.fromkeys(FIELD_NAMES + EXTRA_FIELDS, '')
    fields.update(NoteID='EJU-' + native_id(entry['lemma'], entry['reading']),
                  VocabKanji=entry.get('headword', entry['lemma']),
                  VocabPitch=entry.get('pitch', ''),
                  VocabFurigana=entry['reading_hiragana'], VocabPoS=entry['part_of_speech'],
                  VocabDefSC=entry['definition_sc'], VocabDefTC=entry['definition_tc'],
                  VocabPlus=entry.get('vocab_plus', ''),
                  VocabAudio='[sound:' + audio['word_filename'] + ']',
                  SentKanji1=entry['sentence'], SentFurigana1=entry['sentence_furigana'],
                  SentDefSC1=entry['sentence_sc'], SentDefTC1=entry['sentence_tc'],
                  SentAudio1='[sound:' + audio['sentence_filename'] + ']')
    return fields


def prepare_inventory(args, rules):
    if args.inventory:
        official = read_json(args.inventory)
        metadata = official['metadata']
        if metadata['candidate_basis'] != 'corpus_only' or metadata['split_mode'] != 'B':
            raise ValueError('Expected reviewed, independently tokenized SplitMode.B official inventory')
        old_sources = read_json(args.source_metadata)['sources']
        sources = [s for s in old_sources if s['kind'] == 'jasso_official_public_sample']
        expected_exams = sorted({s['exam_id'] for s in sources})
        if expected_exams != metadata['exams']:
            raise ValueError('Official source metadata and reviewed inventory sittings differ')
        known_sources = {s['id']: s for s in sources}
        for row in official['candidates']:
            for ref in row['raw_references']:
                source = known_sources.get(ref['source_id'])
                if not source or ref['exam_id'] != source['exam_id']:
                    raise ValueError('Unknown source in frozen official evidence')
        cleaning = {'official_text_units_from_reviewed_snapshot': metadata['counters']['text_units']}
        repository_sources, repository_units, repository_cleaning = collect_sources(None, args.exam_dir)
        sources.extend(repository_sources)
        cleaning.update(repository_cleaning)
    else:
        sources, units, cleaning = collect_sources(args.official_manifest, args.exam_dir)
        official_ids = {s['id'] for s in sources if s['kind'] == 'jasso_official_public_sample'}
        official_rules = dict(rules)
        official_rules['inventory_source_sha256'] = {s['id']: s['sha256'] for s in sources if s['id'] in official_ids}
        official_rules['inventory_occurrence_exclusions'] = read_json(ROOT / 'data/occurrence-exclusions.json')['exclusions']
        official = build_inventory([u for u in units if u['source_id'] in official_ids], official_rules)
        repository_units = [u for u in units if u['source_id'] not in official_ids]
    if not repository_units:
        raise ValueError('User-uploaded past papers are required; refusing an official-only release')
    private_contexts = {}
    repository = build_inventory(repository_units, rules, context_sink=private_contexts)
    (ROOT / 'build').mkdir(exist_ok=True)
    write_json(ROOT / 'build/repository-contexts-private.json', private_contexts)
    combined = merge_inventories(official, repository, rules)
    adjustment_path = ROOT / 'data/reference-adjustments.json'
    if adjustment_path.exists():
        combined = apply_reference_adjustments(combined, read_json(adjustment_path), {s['id']: s['sha256'] for s in sources})
    for source in sources:
        source['statistics_role'] = 'primary'
    compressed_json(ROOT / 'data/corpus-official.json', official)
    compressed_json(ROOT / 'data/corpus-repository.json', repository)
    return combined, sources, cleaning


def run(args):
    rules = read_json(ROOT / 'data/selection-rules.json')
    pinned = read_json(ROOT / 'data/input-snapshots.json')
    if pinned['exam_commit'] != EXAM_COMMIT or pinned['teaching_commit'] != UPSTREAM_COMMIT:
        raise ValueError('Configured revisions differ from the source snapshot')
    actual_files = {p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(Path(args.exam_dir).glob('jp-*.json'))}
    if actual_files != pinned['exam_files_sha256']:
        raise ValueError('User past-paper files differ from the pinned snapshot; review and update the source manifest first')
    teaching_bytes = Path(args.upstream_csv).read_bytes()
    teaching_sha = hashlib.sha1(f'blob {len(teaching_bytes)}\0'.encode() + teaching_bytes).hexdigest()
    if teaching_sha != pinned['teaching_tsv_git_blob_sha']:
        raise ValueError('Teaching TSV differs from the pinned upstream revision')
    inventory, sources, cleaning = prepare_inventory(args, rules)
    # Only now may an external teaching resource be opened.
    resources = TeachingResources(args.upstream_csv, rules)
    supplemental_path = ROOT / 'data/supplemental-vocabulary.json'
    supplemental = read_json(supplemental_path) if supplemental_path.exists() else {'notes': []}
    custom = {(e['lemma'], e['reading']): e for e in supplemental['notes']}
    custom_candidates = {cid:e for e in supplemental['notes'] for cid in e.get('candidate_ids', [])}
    decisions_path = ROOT / 'data/editorial-decisions.json'
    decisions = read_json(decisions_path) if decisions_path.exists() else {'exclusions': []}
    exclusions = {e['candidate_id']: e for e in decisions.get('exclusions', [])}
    overrides = {e['candidate_id']: e for e in decisions.get('teaching_overrides', [])}
    audio_path = ROOT / 'data/generated-media.json'
    audio_manifest = read_json(audio_path) if audio_path.exists() else {'notes': [], 'files': []}
    audio_notes = {(e['lemma'], e['reading']): e for e in audio_manifest['notes']}
    groups, gaps = {}, []
    for candidate in inventory['candidates']:
        if not candidate['eligible']:
            candidate['deck_status'] = 'below_threshold_or_nonlexical'
            continue
        cid = candidate['candidate_id']
        if cid in exclusions:
            decision = exclusions[cid]
            if not decision.get('reason') or not decision.get('evidence'):
                raise ValueError('An editorial exclusion needs a linguistic reason and evidence')
            candidate['deck_status'] = 'editorial_exclusion'
            candidate['editorial_reason'] = decision['reason']
            continue
        key = (candidate['lemma'], candidate['reading'])
        entry = custom_candidates.get(cid) or custom.get(key)
        if entry:
            native_key = (entry['lemma'], entry['reading'])
            identity = 'project:' + native_id(*native_key)
            fields = None if args.inventory_only else native_fields(entry, audio_notes[native_key])
            teaching = 'project_authored'
            headword, reading = entry.get('headword', entry['lemma']), entry['reading_hiragana']
        else:
            uid, reason = resources.find(candidate)
            if cid in overrides:
                uid = overrides[cid]['upstream_note_id']
                if uid not in resources.rows: raise ValueError('Unknown teaching override')
            if uid is None:
                candidate['deck_status'] = 'needs_teaching_material'
                gaps.append({k: candidate[k] for k in ('candidate_id','lemma','reading','pos','exam_count','token_count','references','surfaces')} | {'reason': reason})
                continue
            identity = 'upstream:' + uid
            fields = dict(resources.rows[uid])
            fields.update(NoteID='EJU-' + uid, UpstreamNoteID=uid)
            teaching = 'egg_rolls'
            headword, reading = resources.meta[uid]['headword'], resources.meta[uid]['reading']
        group = groups.setdefault(identity, dict(candidates=[], fields=fields, teaching_source=teaching, headword=headword, reading=reading))
        group['candidates'].append(candidate)
        candidate['deck_status'] = 'included'
        candidate['note_id'] = fields['NoteID'] if fields else 'EJU-' + native_id(*native_key)
    compressed_json(ROOT / 'data/corpus-inventory.json', inventory)
    write_json(ROOT / 'data/corpus-inventory-metadata.json', inventory['metadata'])
    write_json(ROOT / 'data/unmatched-review.json', gaps)
    write_json(ROOT / 'data/ambiguous-review.json', [g for g in gaps if g['reason'] == 'ambiguous_teaching_sense'])
    write_csv(ROOT / 'data/corpus-vocabulary.csv', inventory['candidates'],
              ['candidate_id','rank','lemma','reading','pos','exam_count','token_count','raw_exam_count','raw_token_count',
               'corpus_exam_count','eligible','exclusion_reasons','deck_status','exams'])
    write_json(ROOT / 'data/sources.json', dict(accessed_date='2026-12-10',
        official_index='https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/',sources=sources))
    count_summary = dict(corpus_exam_count=inventory['metadata']['corpus_exam_count'],
                         raw_candidates=len(inventory['candidates']),
                         eligible_candidates=inventory['metadata']['eligible_candidates'],
                         teaching_groups=len(groups),missing_teaching_candidates=len(gaps),
                         editorially_excluded=sum(c.get('deck_status') == 'editorial_exclusion' for c in inventory['candidates']))
    if args.inventory_only:
        print(json.dumps(count_summary, ensure_ascii=False, indent=2))
        return count_summary
    if gaps:
        raise ValueError(f'{len(gaps)} eligible EJU candidates need teaching material; see data/unmatched-review.json')
    official_ids = {s['id'] for s in sources if s['kind'] == 'jasso_official_public_sample'}
    for group in groups.values():
        refs = merge_references(group['candidates'])
        group.update(references=refs, exams=sorted({r['exam_id'] for r in refs}), token_count=sum(r['count'] for r in refs))
    selected = sorted(groups.values(), key=lambda g: (-len(g['exams']),-g['token_count'],g['headword'],g['reading']))
    notes, frequency, provenance, official_provenance, repository_provenance = [], [], {}, {}, {}
    version = (ROOT / 'VERSION').read_text().strip()
    corpus_size = inventory['metadata']['corpus_exam_count']
    basic_path = ROOT / 'data/basic-words.json'
    basic_words = ({(w['headword'], w['reading']) for w in read_json(basic_path).get('words', [])}
                   if basic_path.exists() else set())
    section_tags = {'reading': 'EJU::読解', 'listeningReading': 'EJU::聴読解',
                    'listening': 'EJU::聴解', 'writing': 'EJU::記述'}
    for rank, group in enumerate(selected, 1):
        fields = group['fields']
        count = len(group['exams'])
        tier = group_for(count, rules)
        refs = group['references']
        official_refs = [r for r in refs if r['source_id'] in official_ids]
        repository_refs = [r for r in refs if r['source_id'] not in official_ids]
        fields.update(Alt1='',Alt2='',Sort=f'{rank:04d}',EjuExamCount=str(count),
                      EjuTokenCount=str(group['token_count']),
                      EjuCorpusSize=str(corpus_size),EjuRank=str(rank),EjuSources=sources_html(refs))
        tags = ['EJU::' + tier.split(' ',1)[1], 'EJU::过去问', 'anki-eju-decks::' + version]
        tags.extend(sorted({section_tags[r['section']] for r in refs if r['section'] in section_tags}))
        if group['teaching_source'] == 'project_authored':
            tags += ['EJU::原创教材','音频::合成']
        elif fields.get('UpstreamNoteID') in resources.lexicon.onomatopoeia:
            tags.append('オノマトペ')
        if (group['headword'], group['reading']) in basic_words:
            tags.append('EJU::基础词')
        if re.fullmatch(r'[ァ-ヺー]+',group['headword']): tags.append('カタカナ語')
        candidate_ids = [c['candidate_id'] for c in group['candidates']]
        notes.append(dict(fields=fields,tags=tags,deck='EJU 高频词::'+tier,
                          teaching_source=group['teaching_source'],candidate_ids=candidate_ids))
        frequency.append(dict(rank=rank,note_id=fields['NoteID'],headword=group['headword'],reading=group['reading'],
                              exam_count=count,corpus_exam_count=corpus_size,token_count=group['token_count'],
                              official_exam_count=len({r['exam_id'] for r in official_refs}),
                              official_token_count=sum(r['count'] for r in official_refs),
                              repository_exam_count=len({r['exam_id'] for r in repository_refs}),
                              repository_token_count=sum(r['count'] for r in repository_refs),
                              study_group=tier,teaching_source=group['teaching_source'],candidate_ids=candidate_ids,exams=group['exams']))
        provenance[fields['NoteID']] = refs
        official_provenance[fields['NoteID']] = official_refs
        repository_provenance[fields['NoteID']] = repository_refs
    compressed_json(ROOT / 'deck-source/notes.json',dict(schema_version=1,upstream_commit=UPSTREAM_COMMIT,notes=notes))
    tsv = io.StringIO(newline='')
    tsv.write('#separator:Tab\n#html:true\n#notetype column:1\n#deck column:2\n#tags column:45\n')
    writer = csv.writer(tsv,delimiter='\t',lineterminator='\n')
    for note in notes:
        writer.writerow(['EJU 高频词 · egg rolls 模板 v1',note['deck'],*[note['fields'].get(f,'') for f in FIELD_NAMES+EXTRA_FIELDS],' '.join(note['tags'])])
    (ROOT / 'deck-source/notes.tsv.gz').write_bytes(gzip.compress(tsv.getvalue().encode(),compresslevel=9,mtime=0))
    (ROOT / 'deck-source/notes.tsv').unlink(missing_ok=True)
    write_csv(ROOT / 'data/frequency.csv', frequency)
    compressed_json(ROOT / 'data/provenance.json',provenance)
    compressed_json(ROOT / 'data/official-provenance.json',official_provenance)
    compressed_json(ROOT / 'data/repository-provenance.json',repository_provenance)
    tree = read_json(args.upstream_tree)
    index = {r['path']:r for r in tree['tree']}
    generated = {r['filename']:r for r in audio_manifest['files']}
    media = set(re.findall(r'\[sound:([^\]]+)\]', ' '.join(str(v) for n in notes for v in n['fields'].values())))
    media.update(['_SourceHanSerifCN-Medium.otf','_SourceHanSerifJP-Medium.otf','_SourceHanSerifTW-Medium.otf'])
    files = []
    for name in sorted(media):
        if name in generated:
            files.append(generated[name])
        else:
            path='deck-source/medias/'+name
            item=index[path]
            files.append(dict(filename=name,path=path,git_blob_sha=item['sha'],size=item['size'],source='upstream'))
    write_json(ROOT / 'data/media-manifest.json',dict(schema_version=1,upstream=dict(repository='5mdld/anki-jlpt-decks',commit=UPSTREAM_COMMIT),files=files))
    summary=dict(schema_version=2,version=version,candidate_basis='eju_corpus_first',corpus_policy='combined_eju_past_papers',
                 upstream_commit=UPSTREAM_COMMIT,exam_repository_commit=EXAM_COMMIT,exams=inventory['metadata']['exams'],
                 corpus_exam_count=corpus_size,official_exam_count=len({s['exam_id'] for s in sources if s['id'] in official_ids}),
                 repository_exam_count=len({s['exam_id'] for s in sources if s['id'] not in official_ids}),
                 official_pdf_count=len(official_ids),official_pdf_pages=sum(s.get('pages',0) for s in sources),
                 text_units=inventory['metadata']['counters']['text_units'],raw_candidates=len(inventory['candidates']),
                 eligible_candidates=inventory['metadata']['eligible_candidates'],selected_notes=len(notes),
                 covered_candidates=sum(len(n['candidate_ids']) for n in notes),pending_candidates=len(gaps),
                 editorially_excluded=count_summary['editorially_excluded'],
                 selected_by_group=dict(Counter(n['deck'] for n in notes)),
                 teaching_sources=dict(Counter(n['teaching_source'] for n in notes)),
                 media_files=len(files),media_bytes=sum(f['size'] for f in files),cleaning=cleaning,threshold=rules['min_exam_count'],
                 quality_note='Observed frequencies from accessible official public past papers and user-uploaded EJU past papers. Source coverage varies and OCR/transcriptions can contain errors. Original teaching sentences are not exam quotations.')
    write_json(ROOT / 'data/corpus-summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return summary
