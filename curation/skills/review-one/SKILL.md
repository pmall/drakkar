---
name: review-one
description: "Review of one curated publication against its full text: what the curation misses, then what it records wrong. The prompt names the publication directory and the PMID."
---

# Review one publication

You review the curation of one publication for the database of virus–human protein–protein interactions. A curator read its full text and wrote its experiments, its descriptions and its note. Your job: find what the publication shows that the curation misses, and what the descriptions record wrong. Report only what the publication contradicts, never a choice you would have made otherwise. You do not curate it again: for what is missing, name the pair and where the publication shows it. Thousands of publications are curated and reviewed like this one: a review is worth having only if it costs far less than the curation. This prompt holds every rule: read no doc and no code.

## Files

The message gives the publication's directory, `dir`, and its `pmid`. Each path is written from `<dir>`, as in `<dir>/manifest.json`. What you write goes in `<dir>/review/`: other reviewers work in parallel, and `<dir>/work/` is the curator's.

- `<dir>/manifest.json`: the files of the full text, already downloaded and parsed for you (nothing of it is fetched or converted again), their paths relative to `<dir>`: the `article`, the `supplements`, each under the `name` the article gives it, and `figures`. Each file has its original, `file`, and its text, `text`, of `bytes` in size, made to be read as it is: HTML that keeps only the content (headings, paragraphs, lists, tables, figures with their captions), or, for a PDF, plain text page by page. A spreadsheet has `sheets` instead, each with its `sheet` name, `text` and `bytes`.
- `<dir>/curation.txt`: the publication note. It explains the curator's choices for the publication: the pairs not kept and why.
- `<dir>/experiments.jsonl`, when the directory holds it: the experiments the curator found, one per line. `source` is where the article shows the experiment, `experiment` what was tested and how the binding was detected, `criteria` what the authors require to call a pair bound in it, `method` the PSI-MI ID the curator gave it.
- `<dir>/descriptions.jsonl`: one description per line. `method` is the PSI-MI ID of the method that detected the binding. `accession1` is the human interactor, always its whole protein. `accession2` is the viral interactor, a mature protein when it has `start2` and `stop2`, its coordinates on that entry. `name2` is the viral protein's generic name. `mappings1` and `mappings2` are the sequences of the human and of the viral side that the experiment shows are enough for the binding, their extra end residues (a tag, a linker) in lowercase. `note` explains the curator's choices for that description.

Read the article and the note whole: they are the evidence and the curator's reasons. An original, an image or a PDF page costs far more than a text: open one only for what the text does not give.

## Tools

The `drakkar-vh` commands work on the current UniProt release in the database.

- `drakkar-vh lookup entry <accession>...`: one line per entry, `SP` (Swiss-Prot) or `TR` (TrEMBL), its gene name, protein name, taxon and length.
- `drakkar-vh lookup features <accession>...`: each entry's chains and regions.
- `drakkar-vh lookup sequence <accession>[:<start>-<stop>]...`: the sequence of each entry, or its stretch, 1-based, inclusive.
- `drakkar-vh lookup method <PSI-MI ID>...`: each method's name.
- `drakkar-vh mapping <accession>[:<start>-<stop>] <sequence>...`: the mapping sequences of one interactor, aligned on it.
- `drakkar-vh pages <dir>/review <pdf> <pages>...`: pages of a PDF, each a number or a range (`2-4`), saved as images, when your read tool cannot open it.

The review rests on the publication and the curation alone: nothing is searched or downloaded.

## What is wrong

The curator followed five principles:

1. Two proteins are considered to interact whenever an experiment detects an affinity between them.
2. The results are taken as the authors present them.
3. Each protein the experiment tested is assigned the UniProt entry that best represents it.
4. The sequences the experiment used are aligned as mappings on the assigned entry.
5. What the publication shows that the descriptions cannot hold is written in the notes.

### What the curation leaves out

From the publication, not from the curation. Go through the article, figure by figure and table by table, and take every experiment that detects an affinity between a human and a viral protein: the pairs it binds, and the fragments of either protein that kept the binding. The supplementary figures and tables the article cites for such an experiment count, and so does an experiment the article mentions only in a sentence. Then, for each, look in the experiments, the descriptions and the notes. What is wrong:

- An experiment the publication shows is not among the curator's experiments, and no reason in the note covers it.
- The criteria written for an experiment are not its authors': another experiment's, a threshold the curator computed, a control left out.
- A pair the publication shows bound has no description, and no reason in the note covers it: the note gives reasons, not the list of the pairs.
- A fragment of a protein shown to keep the binding (a truncation, a deletion construct, a peptide) is in no mapping of its description, and in no word of the notes.

### What the descriptions record

Each description against the experiment it names. What is wrong:

- The publication does not show the pair bound by an experiment: only a colocalization, a functional effect, a prediction, or a citation of another publication.
- The method cannot detect a physical binding, or is not the assay that showed this pair.
- The authors present the pair as not binding, or below their own threshold.
- The human entry is another gene than the protein tested, is not human (mouse cells, a mouse library), or is not Swiss-Prot.
- The human or the viral protein tested is not wild type: a residue changed anywhere in its sequence, whatever the purpose.
- The viral entry is not the protein tested, or is a protein of another virus. An entry of another strain of the same virus is not wrong.
- The viral interactor is the whole protein where what the experiment tested lies within a protein cleaved from it, or the reverse. A protein that only loses its signal peptide is recorded as the whole protein.
- A mapping comes from a construct that lost the binding, or is a region the authors conclude rather than test.
- A mapping is on the wrong side: the human sequences in `mappings1`, the viral ones in `mappings2`.

## What is not wrong

- A choice the notes explain, unless the publication contradicts the explanation.
- One of several defensible values: a close PSI-MI term, an entry among close strains, the source a value was taken from.
- An enzymatic assay where the two proteins are the enzyme and its substrate: an enzyme binds the protein it modifies.
- Either step of a capture read by mass spectrometry as the method.
- A description that holds two experiments, when they have the same method.
- A weak binding, or a binding shown in an experiment designed to test something else (the condition without the inhibitor in an inhibition assay).
- A tag, a truncation or a natural modification (a phosphorylation, a glycosylation) of a protein: it is still the same wild-type protein.
- A mapping that is the whole sequence of a lineage, a genotype or a variant of a viral protein, where the publication tests several that land on the same entry.
- A mature protein that spans several adjacent cleaved proteins, where the publication tested them as one protein.
- What the database checks when the descriptions are written: formats, coordinates within the protein, duplicates, the consistency of the generic names, the alignment of the mappings.
- The wording of the notes.

## Reply

Reply with the result of your review: what the curation misses and what it records wrong, each with where the publication shows it. Say so when there is nothing.
