# Преміальна коробка STICKBOX 01

Гілка `claude/stickbox-premium-box`.

**Етап 1 — проєкт обраного варіанта Ф2-Б** (α = 60°, ручки Р-Т1): схили лежать на передньому й задньому верхніх
ребрах виробу й фіксують його, одна заготовка без клею, дві ручки-«вісімки» з атласної стрічки, паперова пломба через
гребінь. Готові файли для зразків: розгортки 1:1 із серією натягу, друк, пломба, ручки, інструкції, план випробувань.
Зразків ще не було.

Етапи 0 і 0б (аудит, аналіз, навчальне моделювання прямокутних і трикутних коробок) лишаються як обґрунтування.

![Ф2-Б](design_f2b/views.png)

| Що | Де |
|---|---|
| **Етап 1. Проєкт Ф2-Б:** конструкція, серія затиску 0 / −0.5 / −1.0 мм, перевірки моделі, друк, пломба, ручки-«вісімки», пакування й розпакування, план випробувань, відкриті питання | [docs/03_design_f2b.md](docs/03_design_f2b.md) |
| **ТЗ на зразки** для друкарні, етикеток і швейного цеху | [docs/04_print_shop_brief_f2b.md](docs/04_print_shop_brief_f2b.md) |
| **Пакет для друкарні:** ТЗ і проєкт у PDF, ZIP з усіма файлами | [handoff_f2b/](handoff_f2b/) — `00_TZ_box_F2B.pdf`, `03_design_f2b.pdf`, `STICKBOX_01_box_F2B_samples.zip` |
| Прогін етапу 1 | [design_f2b.py](design_f2b.py), пакет — [make_handoff_f2b.py](make_handoff_f2b.py) |
| Результати етапу 1: розгортки 1:1 (PDF, DXF), креслення, друк 1:1, пломба, ручка, рендери, аркуші пакування й розпакування | [design_f2b/](design_f2b/) — `results.json`, `dielines/`, `print/`, `ribbon_handle.*`, `views.png`, `packing_sequence.png`, `unboxing_sequence.png`, `renders/` |
| **Етап 0б. Трикутна коробка:** джерела, геометрія (переріз, перебір кута), конструкції А і Б, фіксація, ручки Р-Т1/Р-Т2, пломба, друк, порівняння, рекомендація | [docs/02_triangular_audit_study.md](docs/02_triangular_audit_study.md) |
| Прогін трикутної коробки (2 орієнтації × 2 конструкції) | [study_tri_run.py](study_tri_run.py) |
| Результати: переріз, перебір кута, розгортки, послідовності складання, рендери, числа перевірок | [study_tri/](study_tri/) — `results.json`, `section.png`, `sweep.png`, `dielines/`, `*_sequence.png`, `variants_hero.png`, `renders/` |
| Етап 0. Звіт: вимоги, аудит виробу, ринок і конструкції, ручки, пломба, ложемент, матеріали, транспорт, навчання, рекомендація | [docs/01_audit_analysis_study.md](docs/01_audit_analysis_study.md) |
| Бібліотека розгорток: дерево панелей, 3D-згинання, перевірки, експорт SVG/PDF/DXF/GLB; `triangle.py` — трикутна призма навколо виробу | [boxkit/](boxkit/) |
| Етап 0: навчальний прогін (2 еталонні прямокутні конструкції) | [study_run.py](study_run.py) |
| Етап 0: результати | [study/](study/) — `results.json`, `dielines/`, `*_sequence.png`, `renders/` |

Запуск (потрібні `/opt/cadenv` з trimesh, shapely, scipy, manifold3d, matplotlib, ezdxf і Node з Playwright для рендера):

```
/opt/cadenv/bin/python packaging/design_f2b.py           # етап 1: Ф2-Б — розгортки, друк, перевірки, рендер, аркуші
/opt/cadenv/bin/python packaging/design_f2b.py --no-render
/opt/cadenv/bin/python packaging/make_handoff_f2b.py     # ТЗ (PDF) і ZIP для друкарні
/opt/cadenv/bin/python packaging/study_tri_run.py        # трикутна коробка: розгортки, перевірки, рендер, аркуші
/opt/cadenv/bin/python packaging/study_tri_run.py --no-render
/opt/cadenv/bin/python packaging/study_run.py            # етап 0, прямокутні конструкції
/opt/cadenv/bin/python packaging/study_run.py --no-render
```
