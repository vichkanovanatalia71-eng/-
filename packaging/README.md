# Преміальна коробка STICKBOX 01

Гілка `claude/stickbox-premium-box`. Етап 0 — аудит, аналіз і навчальне моделювання (до проєктування).

**Поточна форма — трикутна** (етап 0б): схили лежать на верхніх ребрах виробу й фіксують його. Прямокутні концепції
етапу 0 лишаються як довідка.

**Обрано (2026-12-07): Ф2-Б, ручки Р-Т1, α = 60°** — схили на передньому й задньому верхніх ребрах, одна заготовка
без клею, два стрічкові кільця під дном із петлями над гребенем. Наступний етап — проєкт цього варіанта.

| Що | Де |
|---|---|
| **Етап 0б. Трикутна коробка:** джерела, геометрія (переріз, перебір кута), конструкції А і Б, фіксація, ручки Р-Т1/Р-Т2, пломба, друк, порівняння, рекомендація | [docs/02_triangular_audit_study.md](docs/02_triangular_audit_study.md) |
| Прогін трикутної коробки (2 орієнтації × 2 конструкції) | [study_tri_run.py](study_tri_run.py) |
| Результати: переріз, перебір кута, розгортки, послідовності складання, рендери, числа перевірок | [study_tri/](study_tri/) — `results.json`, `section.png`, `sweep.png`, `dielines/`, `*_sequence.png`, `variants_hero.png`, `renders/` |
| Етап 0. Звіт: вимоги, аудит виробу, ринок і конструкції, ручки, пломба, ложемент, матеріали, транспорт, навчання, рекомендація | [docs/01_audit_analysis_study.md](docs/01_audit_analysis_study.md) |
| Бібліотека розгорток: дерево панелей, 3D-згинання, перевірки, експорт SVG/PDF/DXF/GLB; `triangle.py` — трикутна призма навколо виробу | [boxkit/](boxkit/) |
| Етап 0: навчальний прогін (2 еталонні прямокутні конструкції) | [study_run.py](study_run.py) |
| Етап 0: результати | [study/](study/) — `results.json`, `dielines/`, `*_sequence.png`, `renders/` |

Запуск (потрібні `/opt/cadenv` з trimesh, shapely, scipy, manifold3d, matplotlib, ezdxf і Node з Playwright для рендера):

```
/opt/cadenv/bin/python packaging/study_tri_run.py        # трикутна коробка: розгортки, перевірки, рендер, аркуші
/opt/cadenv/bin/python packaging/study_tri_run.py --no-render
/opt/cadenv/bin/python packaging/study_run.py            # етап 0, прямокутні конструкції
/opt/cadenv/bin/python packaging/study_run.py --no-render
```
