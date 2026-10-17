# Data attribution and transformations

Public source: Chen, D. (2015). *Online Retail* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33.

The [UCI dataset page](https://archive.ics.uci.edu/dataset/352/online+retail) identifies the dataset as licensed under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). The [license text](https://creativecommons.org/licenses/by/4.0/legalcode) governs the source material; its attribution must be retained when sharing the UCI-derived data. No endorsement by the dataset creator or UCI is implied.

The prepared database filters records with missing required transaction fields, non-positive prices or zero quantities; omits CustomerID; rounds unit prices to integer pence; retains signed negative quantities; and adds 11,520 synthetic rows generated with seed 20261016. It contains 539,392 retained UCI rows. Dates retain the supplied local calendar day. Task identities, permissions, policy assignments and fault injections are synthetic.

`data/provenance.json` records the source archive checksum, row counts and scope. `data/prepared_snapshot.json` records compressed and restored database checksums. The original archive is not included. The public-data benchmark selects frequently observed products and is not a representative sample of enterprise queries.

The CC BY 4.0 attribution above concerns the UCI source and its derived data; it does not assign that license to the original software or model outputs in this repository.
