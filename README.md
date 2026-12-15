# SR Știri – sistem de recomandare de știri

Proiect la *Sisteme de Recomandare* (master UPB). Echipa: [Robert-Ion Bolfa], [Artiom ...].

Aplicație web care recomandă articole de știri. Recomandările sunt calculate de **Recombee**
(varianta b din cerințe), pe date reale din **MIND** (Microsoft News Dataset). Noi construim
pipeline-ul de date, configurația Recombee și aplicația Flask care colectează interacțiunile.

## Cum rulez

1. Python 3.10+ și dependențele:
   ```
   pip install -r requirements.txt
   ```
2. Copiază `.env.example` în `.env` și completează `RECOMBEE_DB` și `RECOMBEE_TOKEN`
   (Recombee Admin UI → Settings). `.env` nu se pune în Git.
3. Descarcă MIND-small de pe Hugging Face
   ([reczoo/MIND_small_x1](https://huggingface.co/datasets/reczoo/MIND_small_x1)) și pune
   `MIND_small_x1.zip` în `data/raw/`. Nu trebuie dezarhivat.
4. Pipeline-ul de date (o singură dată):
   ```
   python scripts/01_prepare_data.py          # subset MIND -> data/processed/
   python scripts/02_setup_properties.py      # proprietăți în Recombee
   python scripts/03_upload_items.py          # articolele
   python scripts/04_upload_interactions.py   # click-urile istorice
   ```
5. În Recombee Admin UI creează scenariile din tabelul de mai jos.
6. Pornește aplicația:
   ```
   python app/app.py
   ```
   și deschide http://localhost:5000
7. Verificare rapidă a scenariilor: `python scripts/05_test_recommendations.py U13740 for-you`
8. Opțional, evaluarea: `python scripts/06_evaluate.py`

## Datele

**Sursa:** MIND-small ([msnews.github.io](https://msnews.github.io), Wu et al., ACL 2020),
licență Microsoft Research, uz necomercial. Serverul oficial nu mai permite descărcarea publică,
așa că folosim copia de pe Hugging Face.

| Fișier | Conținut | Folosit pentru |
|---|---|---|
| `news_corpus.tsv` | 65.238 articole: id, categorie, subcategorie, titlu, rezumat, entități Wikidata | catalogul din Recombee |
| `train.csv` | un rând = un articol afișat unui utilizator, cu `click` 1/0 și istoricul lui | interacțiunile din Recombee |
| `valid.csv` | același format, alte zile | evaluare (test set) |

Exemplu real din `train.csv`: impresia 1, utilizatorul `U13740` (9 articole în istoric) a văzut
`N55689` (sports) și `N35729` (news) și a dat click doar pe `N55689`.

**Subsetul** (`01_prepare_data.py`): planul gratuit Recombee permite <20.000 itemi și
<100.000 interacțiuni pe lună, așa că am extras un subset pe utilizatori întregi
(cu tot istoricul lor). Utilizatorul `U13740` e păstrat mereu, ca exemplu.

| | Valoare |
|---|---|
| Rânduri citite din `train.csv` | 3.000.000 (din ~5,8 mil.), din care 121.263 click-uri |
| Articole (`items.csv`) | 10.000, în 15 categorii |
| Interacțiuni (`interactions.csv`) | 48.411 click-uri de la 2.391 utilizatori (~20 / utilizator) |
| Eșantion de evaluare (`valid_sample.csv`) | 73.406 rânduri din `valid.csv` |

Categorii principale: news (3.096), sports (1.739), finance (769), lifestyle (764),
foodanddrink (673), health (566), tv (435), travel (399).

## Mecanismul de recomandare

Sistem **hibrid**, configurat în Recombee:
- **bazat pe conținut**: articole asemănătoare ca text (titlu, rezumat) și categorie;
- **colaborativ (item-to-item)**: „cine a citit asta a citit și…”, din click-urile tuturor;
- **bazat pe cunoștințe**: entitățile Wikidata ale articolelor (proprietatea `entities`).

Fiecare secțiune din aplicație folosește un scenariu Recombee cu altă logică:

| Secțiune | Scenariu | Logică Recombee | Criteriu |
|---|---|---|---|
| Pentru tine | `for-you` | `news:personal` | seamănă cu ce a citit + categoriile lui |
| Citește și | `read-next` | `news:read-next` | seamănă cu articolul deschis |
| Trending acum | `trending` | `news:trending` | citit de mulți recent |
| Ultimele știri | `recent` | `news:recent` | publicat de curând |

Pseudocod pentru o cerere de recomandare:
```
la deschiderea paginii:
    user = cookie["user_id"] (sau uuid nou)
    SetUserValues(user, {lang, device})            # din headerele HTTP
    lista = RecommendItemsToUser(user, 10, scenario="for-you")
    înlocuiește un loc din 10 cu un articol nou din "recent"   # explorare
    afișează lista, cu motivul fiecărei recomandări

la click pe un articol:
    AddDetailView(user, articol)                   # Recombee învață din click
    afișează articolul + RecommendItemsToItem(articol, user, 10, scenario="read-next")
```

## Modelul utilizatorului

| Ce colectăm | Cum | Unde stă |
|---|---|---|
| ID anonim | uuid în cookie | browser + Recombee |
| limba, dispozitivul | headerele `Accept-Language`, `User-Agent` | proprietăți utilizator în Recombee |
| categorii preferate | onboarding (alegere explicită) | proprietatea `fav_categories` |
| articole deschise | `AddDetailView` la fiecare click (implicit) | interacțiuni în Recombee |

## Cold start și long tail

- **Utilizator nou**: vede Trending; la onboarding alege categorii; după primele click-uri
  feed-ul devine personal.
- **Articol nou** (fără click-uri): apare prin conținut („Citește și”) și prin locul de
  explorare (1 din 10 în feed).
- **Long tail**: explorarea și recomandările pe conținut dau șanse articolelor de nișă.

## Probleme întâlnite

- Serverul oficial MIND nu mai e public → copia de pe Hugging Face.
- Varianta de pe Hugging Face are doar ora click-ului, nu și data → data publicării
  (`published`) e generată: ordinea primei apariții, întinsă pe ultimele 7 zile.
- Limitele planului gratuit Recombee → subset de ~50.000 click-uri.

## Structura

```
scripts/   pipeline-ul de date (01–06); 02, 03 și 04 pornesc de la lab02, lab03 și lab06
app/       aplicația Flask
data/raw/  MIND (nu e în Git)
```
