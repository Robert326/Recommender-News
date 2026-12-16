# SR Stiri - sistem de recomandare de stiri

Proiect Sisteme de Recomandare, master UPB.
Echipa: Bolfă Robert-Ion, Artiom Pujleacov

Aplicatie web care recomanda articole de stiri. Pentru recomandari folosim Recombee, iar datele
sunt din MIND (Microsoft News Dataset). Noi am facut pregatirea datelor, incarcarea lor in Recombee,
configurarea scenariilor si aplicatia Flask.

## Rulare

1. Instalare pachete:
   ```
   pip install -r requirements.txt
   ```
2. Se copiaza `.env.example` in `.env` si se completeaza `RECOMBEE_DB` si `RECOMBEE_TOKEN`
   (din Recombee, Settings -> API Logins).
3. Se descarca `MIND_small_x1.zip` de pe Hugging Face
   ([reczoo/MIND_small_x1](https://huggingface.co/datasets/reczoo/MIND_small_x1)) si se pune in
   `data/raw/` (nu trebuie dezarhivat).
4. Pregatirea si incarcarea datelor:
   ```
   python scripts/01_prepare_data.py
   python scripts/02_setup_properties.py
   python scripts/03_upload_items.py
   python scripts/04_upload_interactions.py
   ```
5. In Recombee se creeaza scenariile din tabelul de mai jos.
6. Aplicatia:
   ```
   python app/app.py
   ```
   apoi http://localhost:5000

   Pagini: `/` (pentru tine), `/trending`, `/recent` (ultimele stiri), `/onboarding`,
   `/article/<id>`. Pentru demo, `/login-as/<user>` schimba utilizatorul (ex. `/login-as/U13740`).

Scripturi de test:
- `python scripts/05_test_recommendations.py U13740 for-you` - recomandarile unui utilizator
- `python scripts/07_flow_evolutie.py demo_sport sports 3` - recomandarile inainte si dupa cateva click-uri
- `python scripts/06_evaluate.py` - evaluare cu hit@1 si MRR pe valid.csv

## Dataset

MIND-small ([msnews.github.io](https://msnews.github.io)), stiri de pe Microsoft News cu click-urile
utilizatorilor. Linkul oficial de descarcare nu mai merge, asa ca l-am luat de pe Hugging Face.

Fisiere folosite:
- `news_corpus.tsv` - articolele (titlu, rezumat, categorie, subcategorie, entitati)
- `train.csv` - ce articole i s-au aratat fiecarui utilizator si pe care a dat click
- `valid.csv` - la fel, il folosim pentru evaluare

Exemplu: utilizatorul U13740 a vazut N55689 (sports) si N35729 (news) si a dat click doar pe N55689.

Recombee pe planul gratuit are limita de 20.000 itemi si 100.000 interactiuni pe luna, asa ca am
luat doar o parte: 10.000 de articole si cam 48.000 de click-uri de la aprox. 2.400 de utilizatori.
Cele mai multe articole sunt din news si sports.

Dataset-ul nu are data publicarii articolelor, asa ca am generat-o noi (articolele sunt puse pe
ultimele 7 zile, in ordinea in care apar in date).

## Recombee

Proprietati articole: title, abstract, category, subcategory (string), entities (set),
published (timestamp).
Proprietati utilizatori: lang, device (string), fav_categories (set).

Fiecare sectiune din aplicatie are un scenariu:

| Sectiune | Scenariu | Logica | Endpoint |
|---|---|---|---|
| Pentru tine | for-you | news:personal | Recommend Items to User |
| Citeste si | read-next | news:read-next | Recommend Items to Item |
| Trending | trending | news:trending | Recommend Items to User |
| Ultimele stiri | recent | news:recent | Recommend Items to User |

La toate am lasat `excludeAlreadyRead = true`, ca un articol citit sa nu mai fie recomandat.

Sistemul e hibrid: recomanda dupa continut (titlu, categorie, entitati) si dupa ce au citit alti
utilizatori cu gusturi asemanatoare.

Cum functioneaza in aplicatie:
```
la deschiderea paginii:
    user = id din cookie (sau unul nou)
    se trimit limba si dispozitivul (SetUserValues)
    se cer 10 recomandari din scenariul for-you
    se afiseaza

la click pe un articol:
    se trimite AddDetailView(user, articol)
    se afiseaza articolul si recomandarile din read-next
```

## Ce date colectam despre utilizator

| Ce | De unde |
|---|---|
| id anonim | cookie |
| limba, dispozitiv | headerele Accept-Language si User-Agent |
| categorii preferate | le alege la inceput (onboarding) |
| articole deschise | AddDetailView la fiecare click |

## Teste

U13740, scenariul for-you. In istoric are 9 articole, mai ales news, apoi tv si sports.
Recomandarile sunt cam pe aceleasi categorii:

| Categorie | Istoric | Recomandari |
|---|---|---|
| news | 3 | 5 |
| tv | 2 | 2 |
| sports | 2 | 1 |
| lifestyle | 1 | 1 |
| movies | 1 | 1 |

N55689, pe care a dat click, nu mai apare in recomandari.

U13740, scenariul trending. Apar si categorii pe care nu le citeste (autos, shopping), pentru ca
trending arata ce e popular in general.

demo_nou (utilizator nou, fara click-uri), scenariul for-you. Primeste 10 articole din 9 categorii
diferite.

demo_sport (utilizator nou), scriptul 07_flow_evolutie.py: dupa 3 click-uri pe sport (un articol
UFC si doua NFL), recomandarile din for-you trec de la 1 articol de sport din 10 la 9 din 10.
Se potrivesc si subcategoriile: apar mai ales mma si football_nfl, unele chiar despre aceeasi
lupta (Masvidal vs. Diaz).

## Cold start

- utilizator nou: primeste articole din categorii diferite si trending, apoi alege categoriile
  la onboarding; dupa primele click-uri recomandarile devin personale
- articol nou: poate fi recomandat dupa continut, chiar daca nu are click-uri

## Probleme

- linkul oficial MIND nu mai merge, am folosit copia de pe Hugging Face
- nu exista data publicarii, am generat-o noi
- limitele Recombee sunt pe tot contul, nu pe baza de date: cu filmele de la laborator (8.807)
  am ajuns la 18.807 din 20.000 itemi
- evaluarea iese doar putin peste aleator (detalii mai jos la Evaluare)

## Evaluare

Scriptul `scripts/06_evaluate.py` foloseste valid.csv. Acolo fiecare impresie e o lista de articole
aratate unui utilizator, cu cele pe care a dat click si cele pe care nu.

Pentru fiecare impresie:
1. ii dam lui Recombee doar articolele din impresie (filtru `'itemId' in {...}`) si ii cerem sa le
   ordoneze pentru utilizatorul respectiv
2. ne uitam pe ce loc a ajuns articolul pe care s-a dat click

Metrici:
- hit@1 - 1 daca articolul de pe primul loc e cel cu click, altfel 0
- MRR (mean reciprocal rank) - pentru fiecare impresie calculam 1 / locul articolului cu click
  (locul 1 -> 1, locul 2 -> 0.5, locul 3 -> 0.33...), apoi facem media. Daca sunt mai multe click-uri
  in impresie il luam pe cel mai sus

Exemplu: se arata N1..N5, click pe N3, Recombee ordoneaza N5, N3, N1, N2, N4. N3 e pe locul 2, deci
hit@1 = 0 si 1/2 = 0.5.

Comparam cu doua variante simple pe aceleasi impresii: ordonare dupa popularitate (numarul de
click-uri din datele noastre) si ordonare aleatoare.

Am folosit doar impresiile care au cel putin un click si un articol fara click, cu utilizatori si
articole care sunt in Recombee. Au iesit 122 de impresii de la 109 utilizatori.

| metoda | hit@1 | MRR |
|---|---|---|
| Recombee | 0.164 | 0.346 |
| popularitate | 0.139 | 0.314 |
| aleator | 0.156 | 0.342 |

Recombee iese putin mai bine, dar diferenta fata de aleator e mica si pe 122 de impresii nu e
clara. Motive: majoritatea utilizatorilor din valid au putine click-uri in subsetul nostru, in valid
oamenii dau click mai ales pe articole noi, iar datele de publicare sunt generate de noi. Pe
utilizatorii cu istoric (U13740, demo_sport) se vede mai bine ca recomandarile urmeaza categoriile
pe care a dat click (vezi Teste).

## Structura


```
scripts/   pregatirea datelor si incarcarea in Recombee (02, 03, 04 pornesc de la lab02, lab03, lab06)
app/       aplicatia Flask
data/raw/  MIND (nu e pe Git)
```
