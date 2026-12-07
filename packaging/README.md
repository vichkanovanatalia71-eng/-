# Преміальна коробка STICKBOX 01

Гілка `claude/stickbox-premium-box`. Етап 0 — аудит, аналіз і навчальне моделювання (до проєктування).

| Що | Де |
|---|---|
| Звіт: вимоги, аудит виробу, ринок і конструкції, ручки, пломба, ложемент, матеріали, транспорт, навчання, рекомендація | [docs/01_audit_analysis_study.md](docs/01_audit_analysis_study.md) |
| Бібліотека розгорток: дерево панелей, 3D-згинання, перевірки, експорт SVG/PDF/DXF/GLB | [boxkit/](boxkit/) |
| Навчальний прогін (2 еталонні конструкції під виріб) | [study_run.py](study_run.py) |
| Результати: розгортки, послідовності складання, виріб усередині, числа перевірок | [study/](study/) — `results.json`, `dielines/`, `*_sequence.png`, `renders/` |

Запуск (потрібні `/opt/cadenv` з trimesh, shapely, manifold3d, matplotlib, ezdxf і Node з Playwright для рендера):

```
/opt/cadenv/bin/python packaging/study_run.py            # розгортки, перевірки, рендер, аркуші
/opt/cadenv/bin/python packaging/study_run.py --no-render
```
