# CoinDesign Skill changelog

## 1.1.0 — Non-destructive mask processing

- `cut` and `depth` now default to `--mode mask-only`.
- `mask-only` requires a 1024x1024 source and never resizes, crops, scales, translates, or recenters it.
- The mask is applied only to alpha (artwork) or black background (depth), preserving pixel alignment.
- The previous content-box refit behavior remains available as explicit `--mode auto-fit` for reviewed exceptions.
- Skill prompts now explicitly forbid checkerboard transparency previews, added outer loops/borders, and camera reframing.
- The workflow now requires visual alignment checks and discourages stretching artwork merely to reduce empty-space warnings.
- Depth maps are not independently auto-fitted because that can misalign relief features from their artwork.
