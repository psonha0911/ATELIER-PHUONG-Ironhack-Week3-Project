# Tailor handover v1 · data dictionary

Offline UTF-8 JSON. Each file describes one design. All keys below are required. No extra keys. No approval or submission state. The editable design file remains separate.

| Root key | Type and contract |
|---|---|
| schema_version | Integer 1 |
| source | String `atelier_phuong` |
| rules_revision | String `339c382`, the catalog and rules Git baseline |
| design_id | Original design UUID string in canonical hyphenated lowercase form. New designs use UUIDv4. |
| specifications | Nonempty array in catalog order. Exactly one row per applicable allowed decision with a value or explicit delegation. |

| Row key | Type and contract |
|---|---|
| field_id | Unique catalog ID string from the tables below |
| section | English section string from the corresponding heading |
| field_label | English catalog title string, including question wording |
| status | String `selected` for an explicit answer, `suggested` for a computed default or `delegated` for the recorded question mark |
| option_ids | Ordered string array of catalog option IDs |
| option_labels | Equally long English string array aligned by index. Waistcoat button counts reflect the resolved breasting. |

Both arrays are empty for delegated rows. Other rows have one option except use and style, which allow one or more distinct IDs in selection order. The use option explore must stand alone. Unanswered use and style have no computed options and are omitted. An absent row never authorizes inference of a choice.

Require selected cut=men, type=lounge, lower=pants and pieces=two or three. Only three-piece suits have waistcoat rows. The existing model handles conditional applicability, including pleat direction, lining and lapels. The tables give the union of permitted IDs, including legacy vestCount values. They do not imply that all options apply simultaneously.

Includes wear context and garment choices. Omits balance and shoulderFit, all personal text, measurements, financial data, images and application state. Suggestions may reflect excluded inputs. Treat them as proposals.

## Consultation

| field_id | field_label | Permitted option IDs |
|---|---|---|
| `cut` | Which cut would you like? | men |
| `use` | Where will you wear it? | explore, daily, office, business, lounge, guest, party, marry, casual, smart, summer, travel, evening, ceremony, formal |
| `climate` | What climate do you dress for? | mild, hot, cold |
| `season` | When will you wear it most? | year, spring, summer, fall, winter |
| `frequency` | How often will you wear it? | occasional, weekly, often |
| `priority` | What matters most to you? | versatile, comfort, statement |
| `style` | Which influences appeal to you? | classic, british, italian, naples, american, french, modern, vintage, minimal, structured, soft, hybrid |
| `type` | What shall we make? | lounge |
| `lower` | Which lower garment? | pants |
| `pieces` | Add a waistcoat? | two, three |

## Cloth

| field_id | field_label | Permitted option IDs |
|---|---|---|
| `cloth` | Which cloth interests you? | worsted, woollen, twist, flannel, tweed, linen, cotton, silk, mohair, cashmere, velvet, cord, blend |
| `color` | Which base colour? | navy, coal, black, green, tan, ivory, wine, grey, blue, brown |
| `pattern` | Which pattern? | plain, pin, chalk, glen, pow, window, herring, tooth, eye, texture |
| `scale` | Pattern scale | medium, fine, large |
| `contrast` | Contrast | low, high |
| `shade` | Shade | standard, pale, deep |
| `temperature` | Colour temperature | neutral, warm, cool |

## Jacket

| field_id | field_label | Permitted option IDs |
|---|---|---|
| `fit` | How much room feels right? | regular, slim, loose |
| `breast` | How should the jacket close? | single, double |
| `structure` | How defined should the shoulders be? | tailored, soft, bare |
| `canvas` | How should the front be supported? | half, full, fused |
| `waist` | How defined should the waist be? | shaped, straight, strong |
| `length` | Where should the jacket end? | classic, short, long |
| `vent` | How should the back open? | side, center, none |
| `lining` | How much lining? | full, half, none |
| `pad` | Padding | regular, thin, thick, none |
| `extend` | Shoulder reach | natural, extended |
| `head` | Sleeve head | plain, rope |
| `drape` | Chest drape | clean, full |
| `stance` | Button point | normal, high, low |
| `quarters` | Front quarters | round, open, square |
| `arm` | Sleeve length | normal, short, long |

## Lapels

| field_id | field_label | Permitted option IDs |
|---|---|---|
| `lapel` | Which lapel shape? | notch, peak, shawl |
| `width` | How wide should the lapels be? | normal, narrow, wide |
| `facing` | Which lapel finish? | self, satin, grosgrain |
| `gorge` | Gorge height | mid, high, low |
| `angle` | Gorge angle | flat, steep |
| `belly` | Lapel edge | flat, curved |
| `roll` | Lapel roll | soft, pressed |
| `flower` | Lapel buttonhole | yes, no |

## Finishing

| field_id | field_label | Permitted option IDs |
|---|---|---|
| `sb` | How many front buttons? | two, one, three |
| `db` | Which double-breasted layout? | six2, four2, six1 |
| `buttons` | Which buttons? | horn, covered, metal |
| `pocket` | Which hip pockets? | flap, jet, patch, slant |
| `ticket` | Add a ticket pocket? | no, yes |
| `sleeve` | How many cuff buttons? | four, three, one |
| `welt` | Breast pocket | straight, boat |
| `spacing` | Cuff spacing | spaced, kiss |
| `working` | Cuff buttonholes | no, yes |
| `finish` | Button finish | matte, shine |
| `tone` | Horn colour | dark, light |
| `stitch` | Lapel stitching | none, pick, edge |
| `inside` | Inside pockets | one, two |
| `liningColor` | Lining colour | wine, navy, grey |
| `liningPattern` | Lining pattern | plain, pin |
| `liningFiber` | Lining material | cupro, silk |

## Trousers

| field_id | field_label | Permitted option IDs |
|---|---|---|
| `rise` | Where should the trousers sit? | mid, high, low |
| `band` | How should the waistband fasten? | loops, adjust, extended, gurkha, plain, tab |
| `pleat` | How many pleats per side? | flat, one, two |
| `direction` | Which way should folds open? | forward, reverse |
| `leg` | Which leg line? | straight, taper, wide |
| `break` | How much fabric at the shoe? | slight, none, full |
| `turn` | Turn up the hem? | no, small, deep |
| `bandWidth` | Band depth | regular, wide |
| `braces` | Suspender buttons | no, yes |
| `thigh` | Thigh ease | normal, room |
| `opening` | Hem width | normal, small, wide |
| `frontPocket` | Front pockets | slash, vertical |
| `rearPocket` | Rear pockets | jet, flap, none |
| `crease` | Pressed crease | yes, no |

## Waistcoat

| field_id | field_label | Permitted option IDs |
|---|---|---|
| `vest` | How should the waistcoat close? | single, double |
| `vestColor` | Which waistcoat colour? | self, grey, ivory, wine, white |
| `neck` | Which neckline? | v, low, u, high |
| `vestLapel` | Lapels on the waistcoat? | none, shawl, peak, notch |
| `vestCount` | How many rows of buttons? | five, six, three, four, two |
| `points` | Waistcoat hem | pointed, square, round |
| `vestLength` | Waistcoat length | normal, long, short |
| `vestFit` | Waistcoat fit | fitted, easy |
| `vestPocket` | Waistcoat pockets | jet, flap, welt |
| `back` | Waistcoat back | satin, self, strap |
| `adjuster` | Back adjuster | yes, no |
| `vestStance` | Where should the first waistcoat button sit? | natural, high, low |
| `vestWidth` | How broad should the waistcoat lapel be? | standard, slim, wide |
| `vestMaterial` | Which contrasting fabric? | wool, silk, pique |
