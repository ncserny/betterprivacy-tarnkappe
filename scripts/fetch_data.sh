#!/usr/bin/env bash
# Downloads the human-annotated corpora used for training and evaluation into data/.
# Licences: UNER (CC BY-SA 4.0), GermEval 2014 (CC BY 4.0), WNUT 2017 (CC BY 4.0), Broad Twitter Corpus (CC BY 4.0), Presidio synth (MIT),
# WikiNER fr/es and MultiCoNER v2 fr/es (CC BY 4.0).
set -euo pipefail
mkdir -p data && cd data
[ -d UNER_English-EWT ] || git clone --depth 1 https://github.com/UniversalNER/UNER_English-EWT
[ -d UNER_German-PUD ]  || git clone --depth 1 https://github.com/UniversalNER/UNER_German-PUD
if [ ! -d NER-datasets ]; then
  git clone --depth 1 --filter=blob:none --sparse https://github.com/davidsbatista/NER-datasets
  (cd NER-datasets && git sparse-checkout set GermEval2014 WNUT17)
fi
[ -d broad_twitter_corpus ] || git clone --depth 1 https://github.com/GateNLP/broad_twitter_corpus
mkdir -p presidio-research
[ -f presidio-research/synth_dataset_v2.json ] || curl -sSL -o presidio-research/synth_dataset_v2.json \
  https://raw.githubusercontent.com/microsoft/presidio-research/master/data/synth_dataset_v2.json
[ -f presidio-research/templates.txt ] || curl -sSL -o presidio-research/templates.txt \
  https://raw.githubusercontent.com/microsoft/presidio-research/master/presidio_evaluator/data_generator/raw_data/templates.txt
# French and Spanish (CC BY 4.0): WikiNER (silver, from Wikipedia links) and MultiCoNER v2 (gold, lower-case)
mkdir -p wikiner multiconer
[ -f wikiner/aij-wikiner-fr-wp3.bz2 ] || curl -sSL -o wikiner/aij-wikiner-fr-wp3.bz2 https://ndownloader.figshare.com/files/9446338
[ -f wikiner/aij-wikiner-es-wp3.bz2 ] || curl -sSL -o wikiner/aij-wikiner-es-wp3.bz2 https://ndownloader.figshare.com/files/9446332
for l in FR-French/fr ES-Spanish/es; do for s in train dev; do
  [ -f multiconer/${l##*/}_$s.conll ] || curl -sSL -o multiconer/${l##*/}_$s.conll \
    https://multiconer.s3.us-west-2.amazonaws.com/multiconer2023/${l}_$s.conll
done; done
