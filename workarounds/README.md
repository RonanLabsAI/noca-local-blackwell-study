# Workarounds until upstream fixes

These patches are unofficial stopgaps for `NVIDIA/NOCA` at commit `c0b61d3ed4c209803c2dbb524343b788b86af27a` (v0.0.1). NVIDIA does not take outside pull requests. Apply them on a local checkout of that commit, then drop them once the matching GitHub issue is fixed upstream.

Each patch was checked with `git apply --check` on a clean tree at `c0b61d3`. Export the optional flags in the environment of the patched Python agent. Run `noca-agent config` there to verify startup. The `RONANLABS_NOCA_` prefix keeps these switches separate from the settings parsed by NOCA.

## 65 — short placeholder API keys corrupt audit logs

**Local placeholders only.** The patch skips substring redaction for *all* configured secrets shorter than eight characters. A real short credential can therefore appear in the audit log. Prefer a unique, long dummy key on unauthenticated local servers. Leave the stock redactor enabled whenever short credentials could be real.

- **Fixes:** `audit.redact()` no longer treats a secret shorter than 8 characters as a substring to replace. A placeholder such as `x` was rewriting ordinary words (`executor` became `e[redacted]ecutor`) in the SQLite event ledger.
- **Issue:** https://github.com/NVIDIA/NOCA/issues/65
- **Apply:** from a NOCA checkout at `c0b61d3`:

```bash
git apply /path/to/65-audit-short-secret.patch
```

- **Upstream has fixed it when:** `agent/src/noca_agent/audit.py` skips short secrets (or matches only whole tokens) before `str.replace`, and a key of `x` leaves the word `executor` unchanged in an audit record.

## 66 — opt-in flat action schema for local VLM servers

- **Fixes:** `needs_flat_actions()` still turns on for model names containing `gemini`, and also when `RONANLABS_NOCA_FLAT_ACTIONS` is `1`, `true`, `yes`, or `on`. Local OpenAI-compatible servers can then advertise one flat `computer_action` object instead of the 12-variant nested union that stalls grammar compilers. Validation of the real action schema is unchanged.
- **Issue:** https://github.com/NVIDIA/NOCA/issues/66
- **Apply:**

```bash
git apply /path/to/66-flat-action-schema.patch
export RONANLABS_NOCA_FLAT_ACTIONS=true
```

- **Upstream has fixed it when:** a documented config flag (environment variable or `agent.toml`) selects `FlatActionSchema` for a model whose name does not contain `gemini`, without this patch.

## 67 — Gemma-4 coordinates in [0..1000] read as pixels

**Use only for a fixed, verified normalized point stream.** The flag affects the whole process. The patch recursively rescales every numeric x/y pair with both values in [0, 1000], even when the action declares a different coordinate space. It cannot distinguish an actual pixel from a normalized value. It leaves region widths and heights unchanged, and an endpoint of 1000 maps to W or H, outside the last pixel. Keep it off for mixed models, variable capture sizes, crops, regions and pixel-native output. Check the model with its actual tool prompt before enabling the workaround.

- **Fixes:** before `computer_action` is posted, if `RONANLABS_NOCA_COORD_NORM_1000` is set to `WxH` (for example `1280x800`), point `x`/`y` values in `[0, 1000]` are rescaled with `x * W / 1000` and `y * H / 1000`. Leave the variable unset and behavior matches stock NOCA. Models that already emit real pixels (GLM-5.3-Flash in our grounding set) should not use this flag.
- **Issue:** https://github.com/NVIDIA/NOCA/issues/67
- **Apply:**

```bash
git apply /path/to/67-norm-1000-coordinates.patch
export RONANLABS_NOCA_COORD_NORM_1000=1280x800
```

- **Upstream has fixed it when:** NOCA accepts a normalized coordinate space (or a per-model rescale) and a Gemma-4 click that was about `(467, 386)` on a `1280x800` frame lands near `(598, 309)` without this environment variable. On 19 Dec 2026, an NVIDIA collaborator said they planned to work on the fix early the following week.

## Notes

These files are not part of NVIDIA/NOCA. They can drift as soon as upstream moves past `c0b61d3`. Re-check with `git apply --check` before you rely on them.
