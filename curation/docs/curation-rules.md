# Curation rules

The biological rules of curation: what is curated, and how each value of a description is identified. The `curate-one` skill's prompt (`curation/skills/curate-one/SKILL.md`) is derived from them: the same rules as instructions for the curator, with the ordered lists that make its choices reproducible. A rule changes here, then there. The method is the one published in the PNAS 2024 SI appendix (doi:10.1073/pnas.2308776121), with the alignment of a mapping brought to 90 % and its sources widened beyond the article.

## Principles

Every rule below derives from five principles, which also decide any case no rule decides:

1. Two proteins are considered to interact whenever an experiment detects an affinity between them.
2. The results are taken as the authors present them.
3. Each protein the experiment tested is assigned the UniProt entry that best represents it.
4. The sequences the experiment used are aligned as mappings on the assigned entry.
5. What the publication shows that the descriptions cannot hold is written in the notes.

## The publication

A publication is curated from its full text, with its supplementary files. What the authors present is taken with the thresholds they apply: a threshold is never guessed, nor recomputed from the methods or otherwise.

## The experiment

An experiment is one assay of the publication that detects a human and a viral protein bound to each other.

It must detect a physical interaction: binary methods (co-crystal, Y2H) and complex-detection methods (co-IP…). An enzymatic assay does when the two proteins are the enzyme and its substrate, never the modifier it attaches: an enzyme binds the protein it modifies. Never an assay that shows colocalization, a functional interaction, or that cites an interaction shown elsewhere. An assay designed to test something else is an experiment as soon as it detects the bait bound to the prey: in an inhibition assay, the condition without the inhibitor.

An experiment gives its pairs by its own criteria: those by which its authors call a pair bound, never another experiment's. Any affinity it shows between two proteins is an interaction, however weak. What it adds without its being detected bound — an inhibitor, a competitor, a blocking peptide — is neither an interactor nor a mapping.

Two assays that detect the binding in a different way, or that call a pair bound by different criteria, are two experiments. A capture read by mass spectrometry is one experiment in two steps.

The method of an experiment is the term of the PSI-MI interaction detection method branch (MI:0001) that describes what the experiment did, whatever its authors call it and whatever the terms of the other experiments. It says how reliable the interaction is: a more general or a more specific term is fine, a term for another assay is wrong. When no PSI-MI term describes the assay, the closest term of that branch is taken. A capture read by mass spectrometry has the method mass spectrometry studies of complexes, and the notes name the capture.

## The description

The scope is virus–human (vh) protein–protein interactions.

A description is a bait, a prey and the method that detected their binding: a pair that two experiments show with the same method is one description, which holds the mappings of both. Its mappings are the subsequences of the bait or the prey that the experiment shows are enough for the interaction. Every pair the publication shows is written: it is a description, or it is not kept because a rule fails. The publication note gives the reasons pairs were not kept, not their list.

A description records what its publication demonstrates, never what is concluded from it: a mapping is never a region concluded from the results.

Each value — accessions, coordinates, generic names, mappings — is right: the publication determines it, with no doubt and no judgement call. Where no value can be right, because the publication does not determine it or its authors err or contradict themselves, a value that is not wrong is recorded instead: one the publication supports and that can be defended. Such a value is not an error. A value that was never verified is wrong.

Where the publication gives a value in several ways, the most direct is used: what it writes, before what is inferred from it. When two sources of the publication disagree, the more direct one is used. When nothing in the publication decides between values equally supported, the curator chooses one that is not wrong.

## The interactors

Each interactor is a UniProt entry, of the current UniProt release in the database. A human interactor is always its whole protein. A viral interactor is a whole protein or a mature protein.

The interactor is what the experiment shows interacting, never its construct: a tag (GFP, FLAG, HA, GST fusions…) or a truncation leaves it the same, wild-type protein. When the publication names only a protein family or a complex (e.g. "Sec61", "14-3-3") where an experiment tested one protein, the interactor is the member the evidence points to: the construct, the primers, the antibody, the cited source.

The host protein must be human and wild type, and the viral protein wild type: this requires checking cell lines, plasmids, cDNA library origin, primers. Without evidence that the host protein is human and wild type, it is not kept. A changed residue anywhere in a protein's sequence, whatever the purpose of the change (a catalytically dead enzyme included), makes the protein not wild type. A natural post-translational modification — a phosphorylation, an acetylation, a glycosylation — changes no residue: the protein is still wild type.

A human interactor's entry is always the Swiss-Prot entry of the human protein the publication tested, found from what the publication gives: a UniProt accession, a gene name or another identifier, a sequence. When the publication gives something other than a Swiss-Prot entry (a TrEMBL accession, an isoform, an old identifier), the Swiss-Prot entry of the same protein is taken. A viral interactor's entry is the entry of the current UniProt release that records the protein the publication tested as exactly as possible, always among the entries of its virus: an entry of another virus is wrong, however close its sequence.

What the publication gives to identify the protein decides: the UniProt accession it gives; otherwise anything else that identifies the protein (a GenBank, RefSeq or PDB accession, a clone, a plasmid, a commercial construct, a viral protein with its strain, a sequence), which designates an entry, or the closest to it when UniProt does not have it; when it gives nothing, an entry of the virus for that protein.

UniProt holds only some strains of each virus, and often several entries for one. Among several entries, the closest to what the publication reports is taken, by its strain and by its sequence, neither before the other. Between entries about as close, a few residues apart, a Swiss-Prot one is taken: it is the reference. An entry built in a laboratory (a fusion with a reporter, a chimera of two strains) or a fragment is taken only when the virus has no natural, whole entry for the protein. The description note gives what the choice rests on: the publication's strain, the entry's, and the identity when the sequence is known.

The entry of a human or of a viral protein is given up only when finding it is really impossible: the pair is then not kept, and the publication note says what was tried.

## The generic name

Viral protein names are not standardized, and the same protein spans many UniProt entries, one per strain. So the curation gives each viral interactor a generic name: one name for the same protein, whatever its entry. Once the protein is identified, it takes the name the database already uses for it, in its strain, then its virus, then its family, rather than the publication's spelling (`orf6`, not `orf-6`; all "non-structural protein 1" variants → `NS1`). A protein the database does not name yet takes the short name UniProt's annotation gives it or its chain, otherwise the publication's name, in the form its neighbours use.

The database refuses two names for the same interactor (entry, start, stop), and the same name for two interactors of an entry. It does not check that the names agree across entries: a later pass deals with that.

## The mature protein

Many viral proteins are made as a larger protein that is then cleaved: a polyprotein into its proteins, or a protein such as the SARS-CoV-2 spike into S1 and S2. Drakkar records each cleaved protein as a mature protein: the UniProt entry it is cleaved from, with its start and stop on that entry's sequence (DENV1 NS5 = `B5AGU1[2494-3392]`).

A publication that tested a cleaved protein, or a part of one, is curated on that cleaved protein and not on the whole protein: an interaction of the receptor-binding domain of the spike is an interaction of S1. Occasionally a publication tests several adjacent cleaved proteins as one protein, such as a protease with its cofactor; they are then recorded as a single mature protein, when that makes sense biologically. A protein that only loses its signal peptide is recorded as the whole protein.

The coordinates of a mature protein are the boundaries the publication gives, when the entry has the sequence the publication used (same strain or clone; a shift in numbering is corrected). Otherwise they are those of UniProt's annotation of the entry, its chain, peptide or propeptide feature for the mature protein, then those of the mature peptide feature of the entry's GenBank or RefSeq record. When none gives them, they are established as well as possible, for instance from the chain of another strain's entry, carried over by alignment.

## The mapping <a id="mapping"></a>

The interactor is identified first — the whole protein, or the mature protein the mapping belongs to — then the mapping within it: the part of the interactor the bait or prey construct carried.

A mapping is a part of its interactor, of at least 4 residues: a shorter sequence is of no use. A construct that kept the binding and is shorter than its interactor is a mapping, however little it lacks. A peptide of 20 residues or less is a mapping like any other, and easy to miss.

There is one exception. UniProt does not hold every lineage, genotype or variant of a viral protein: when a publication tests several of one protein and they land on the same entry, they collapse into one description. The whole sequence of each is then written as a mapping, so that the sequences tested are not lost, and the description note names each.

A mapping belongs to one side of one description, so to its method. A description holds every mapping its publication shows, several per side if so.

A mapping is the sequence used in the experiment, or as close to it as possible, never adapted to UniProt: the downstream work uses these sequences.

The sequence of a mapping comes from the most direct source the publication offers:

- the sequence the publication writes, in its text, a figure, a table or a supplementary file;
- the coordinates it gives on its own sequence (its strain, its clone): the subsequence at those coordinates, from UniProt or another database;
- the coordinates it gives on another sequence it names (a reference strain, a numbering it states): the region they designate, carried over to the publication's sequence when it is known, otherwise taken on that other sequence;
- a construct it names without coordinates (a deletion mutant, primers, a commercial or deposited construct, a construct of a cited publication): the subsequence of the publication's sequence within the boundaries the construct's own record gives, the primers, the supplier, the plasmid record or the cited publication.

When none of these gives it, the sequence the construct carried is established as well as possible.

A mapping's residues that are not on its interactor are kept: a tag, a linker, or the protein's own residues outside the interactor, such as the initiator methionine before a mature protein or residues of the protein it is cleaved from, past its end. These extra end residues are named `nter` (at the mapping's start) and `cter` (at its end).

A mapping must reach 90 % identity on its entry, which tolerates the differences between strains, UniProt holding few of them. One below 90 % is not kept, and is a curation smell: a sign of an error in the mapping or in the chosen entry, to look at again.
