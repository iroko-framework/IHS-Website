# Masthead names

Edit this table, then run `python tools/wordmark/build_wordmark.py` from the repo root. The script rebuilds `assets/og-home-animated.gif` and updates its version tag in `index.html`.

- Rows play in the order listed. The first row is the anchor name: it opens the loop with no label, then returns, with its label, before every group of three names.
- **label** is the tradition line shown under "Historical Society". Leave it empty for no label.
- **show**: `yes` or `no`. Set `no` to take a name out of the rotation without deleting the row.
- Use `·` (middle dot) between traditions in a label.
- The masthead font (Cinzel) has no Yoruba subdot letters (ẹ, ọ, ṣ). The script stops and names the character if a name needs one.

| name           | label                         | show |
| -------------- | ----------------------------- | ---- |
| Iroko          | Lucumí · Candomblé · Yoruba   | yes  |
| Loko           | Fon · Arará · Haitian Vodou   | yes  |
| Papa Loko      | Haitian Vodou                 | yes  |
| Mapou          | Haitian Kreyòl                | yes  |
| Kitembo        | Candomblé Angola              | yes  |
| Loco           | Candomblé Ketu                | yes  |
| Loko           | Candomblé Jeje                | yes  |
| Gameleira      | Candomblé                     | no   |
| Munanso Nsambi | Regla Conga                   | yes  |
| Nkunia Lemban  | Regla Conga                   | yes  |
| Ukano Bekonsí  | Abakuá                        | yes  |
| Àràbà          | Yoruba                        | yes  |
| Loko           | Winti                         | yes  |
| Yaxché         | Maya                          | yes  |
| Sumaúma        | Tupi (Brazil)                 | yes  |
| Lupuna         | Quechua (Amazonian Peru)      | yes  |
| Pōchōtl        | Nahuatl (Aztec)               | yes  |
| Aragbá         | Lucumí                        | yes  |
| La Ceiba       | Taíno · Afro-Cuban traditions | yes  |
| Iggi-Olorun    | Lucumí                        | yes  |
