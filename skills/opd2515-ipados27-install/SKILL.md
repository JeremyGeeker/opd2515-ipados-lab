---
name: opd2515-ipados27-install
description: >-
  One-click, agent-executable 0→1 installation and Next-slot upgrade for OPPO Pad Mini
  (OPD2515 / OP6548L1) running iPadOS 27.0.1 (24A446) on Apple Silicon macOS. Builds the
  172-patch kernel, 4 KiB AppleAuthStore runtime and ADT locally from the pinned upstream
  flasher, automatically applies and verifies the WeChat 8.0.81 text_fixups, and writes
  only the Next slot with p17 backup/rollback. Since v0.1.6 it optionally serves the
  locally built six-file bundle through the `opd_bridge.py` Mac bridge (signed feed, TOFU
  fingerprint, `--no-apply` dry-run) to the `OPD 更新` iPadOS app. Use when a user asks to
  install or upgrade OPD2515 iPadOS 27 from zero, rebuild the kernel/runtime locally, make
  sure the WeChat 8.0.81 startup fix is included in the install, or update NEXT from the
  iPad app through the safe Mac bridge.
  The v0.1.6 Mac bridge / `OPD 更新` app is shelved from the next release: it requires a
  Mac and cannot update from one device, so do not use or recommend it; use this skill's
  one-click build/install/upgrade stages instead.
---

# OPD2515 iPadOS 27 One-Click Install + OPD Update Bridge (v0.1.6)

This skill is the agent-executable, deterministic front end for the public release
[`opd2515-ipados-lab`](https://github.com/JeremyGeeker/opd2515-ipados-lab). It turns the
long `INSTALL_FROM_ZERO.md` runbook into resumable stages while keeping the destructive
steps gated.

**Core guarantee:** every build applies the two WeChat 8.0.81 `text_fixups` via
`patches/0004-wechat-8.0.81-text-fixups.patch`, then extracts the ADT from `payload.img`
and **fails the build if either rule is missing**. A user who installs through this skill
does not need to remember the manual §5.5 step.

**v0.1.6 addition (optional):** the skill ships `scripts/opd_bridge.py`, a Mac-side bridge
that serves only a signed manifest/status/ack to the `OPD 更新` iPadOS app and, after the
user confirms in the app, replays `install --mode next --confirm-write --force-install`
through the audited one-click engine. The six-file bundle stays on the Mac (no ADT/vroot/
addon/trustcache/toml bytes over HTTP). See [§8](#8-tablet-updater-v016) and
[docs/tablet-updater.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/tablet-updater.md).

**SHELVED from the next release:** OPD Update still requires a Mac to build the
device-specific six-file bundle and to write p17 from ColorOS; the iPad app only verifies the
signed manifest and requests a reboot. Single-device update is not implemented. Do not
install, use or recommend the `OPD 更新` app or `opd_bridge.py`; the v0.1.6 material is kept
for audit only. Use the one-click build/upgrade stages instead.

## 0. Scope and preconditions

**0→1 boundary (read this first).**

- **Included in automation:** release/workspace bootstrap, Build #51.7 patch application,
  lab patches (`0001`–`0003` semantics; `0056`–`0061`), WeChat fixup `0004`, firmware
  extraction and pin alignment, IPSW fetch, runtime/Data-seed build, baseline build for a
  fresh p17, final kernel/payload/ADT/vroot build, AppleAuthStore 4 KiB runtime build and
  merge, first-time p17 setup, existing p17 Next atomic upgrade, p17 backup/readback, and
  local/serial-log verification.
- **Not automated by design:** Bootloader unlock and the first creation of the p16
  `unixnu` partition (GPT + F2FS userdata shrink). Both are high-risk, device-specific
  prerequisites. Do not improvise them; use the original project for BL unlock and
  [INSTALL_FROM_ZERO.md §3.3](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/INSTALL_FROM_ZERO.md)
  / [`references/first-time-p16.md`](references/first-time-p16.md) for p16. The skill stops
  cleanly if p16 is missing and can be resumed after p16 exists.
- **Requires:** Apple Silicon Mac with full Xcode, Homebrew prerequisites from INSTALL
  §2.2, Python 3.11+ (3.12 recommended), ~120 GiB free disk, an OPD2515 on ColorOS with
  unlocked BL + Root ADB, and a user-supplied official **iPadOS 27.0.1 (24A446)** IPSW.
- **Never** flash the prebuilt `kernel-next.macho` from a release on a different device.
  This skill always builds with your own `unixnu.local.toml` (`unique_chip_id`) and your
  own extracted runtime/firmware.

## 1. Fast path (existing p17 Next → final build + upgrade)

Run from an extracted release bundle (or from the repository when `--release-dir` points
to one):

```sh
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw \
  --confirm-write
```

- Without `--confirm-write`, `run` performs the entire host build and package validation
  and **does not write the device**.
- `--until <stage>` stops after `bootstrap`, `prepare`, `runtime`, `baseline`, `patches`,
  `build`, `auth`, `package`, `install`, or `verify`.
- `run` is resumable. State, logs and backups live under `~/opd2515-oneclick/`
  (`--state-dir`), and the workspace defaults to `~/opd2515-work` (`--work`).
- Before writing p17 the script runs upstream `preflight_check.py`, backs up the whole
  512 MiB p17 to `backups/p17-before-*.img`, runs `atomic_upgrade_p17.py --slot next`
  (6/6 cold-read verification, `IDENTITY.BIN` unchanged) and records a full p17 readback.
  **Stable is never written** on the upgrade path.

### Installing the standalone skill (hand to another agent)

The release also attaches `opd2515-ipados27-install-skill-0.1.6.zip`. Unzip it and give
the directory to the agent; `release.json` pins the matching release tarball URL and
SHA-256. The agent runs the same commands. The skill is also present inside the release
tarball at `skills/opd2515-ipados27-install/`.

## 2. What the stages do

| Stage | Effect | Device writes |
|---|---|---|
| `bootstrap` | Verify release; clone pinned flasher `f87ae55`; clone/apply Build #51.7 workspace | none |
| `prepare` | Probe device/p16/p17/Data headroom; extract firmware; auto-align firmware pins; write `unixnu.local.toml`; `defconfig`, `fetch`, `ipsw fetch` | none (read-only ADB) |
| `runtime` | Temporarily enable runtime + AdrenoMetal; `./unixnu runtime --init-data`; restore safe `board.toml`; pin runtime paths | none |
| `baseline` | First-time only: build Build #51.7 baseline kernel/payload, SHNGROOT v2 if needed, full-kit with safe first-boot menu | none |
| `patches` | Apply `0001`, `0002`, XNU `0056`–`0061` + `series`, `KeyStoreProbe-bootargs.diff`, and WeChat `0004`; verify rules | none |
| `build` | `./unixnu kernel` (172 patches) + `./unixnu payload`; verify 15 markers; extract ADT + vroot; assert both WeChat rules in ADT | none |
| `auth` | Clone `AppleAuthStore@808f303`; build 4 KiB stage (correct `mkdir daemons` order); fetch FP engines; extract `GKCentralCache.momd`; add launchd plist to a clean base addon; call `tools/build_auth_runtime.py` | none |
| `package` | Build 6-file `esp-update` (kernel, ADT, **vroot**, addon, trustcache, toml) + `SHA256SUMS.txt`; upstream dry-run | none |
| `install` | Upgrade existing p17 Next **or** set up a fresh p17 from the baseline kit (first-time) | yes (`--confirm-write`) |
| `verify` | Re-check kernel markers, ADT rules, hashes, bundle; optionally scan a serial log | none |

Exit codes: `0` success/dry-run, `2` usage, `3` safety/blocked, `10` user action required
(reboot/first boot), `1` runtime failure.

## 3. First-time device (no p17 yet)

The skill handles fresh p17 creation, but the first boot must be done with the baseline
Stable kernel so the Data volume and the `0061` marker (`ls-store-rebuilt-4`) exist before
the 172-patch Next kernel boots. This avoids the external-device failure in issue #7
(`[opd-index] skipped precheck` / `ls_status=-3` → SpringBoard loop).

1. Ensure BL is unlocked and p16 `unixnu` exists (see §0).
2. Run:
   ```sh
   python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
     --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw \
     --allow-p16-write --confirm-write
   ```
   - If p16 has no SHNGROOT, the agent must confirm the device owner's backup and accept
     the p16 write (`--allow-p16-write`). The skill builds and writes SHNGROOT v2, then
     creates p17 with the **baseline** Stable/Next pair. The first-boot menu
     **defaults to `STABLE - iPadOS 27`** (never Next). When SHNGROOT was just written,
     it also contains a one-time `INIT - iPadOS 27 (one-time data-reset=1)` entry that
     the user must select manually once; INIT is deliberately not the default so an
     unattended reboot cannot run `data-reset=1` twice.
   - If Android has not exposed `sda17` yet, the upstream script returns
     `reboot_required`; the skill exits `10`. Run `adb reboot`, reconnect ColorOS, and
     rerun the same command to finish Phase 2.
3. Follow the printed instructions:
   - **Fresh SHNGROOT:** on the first boot, manually select `INIT` once (default is
     `STABLE`), enter the desktop, reboot, then boot `STABLE` once. Never select `INIT`
     again. The final upgrade removes the INIT entry.
   - **Existing SHNGROOT:** boot `STABLE` once.
4. Return to ColorOS (Root ADB), then finish the Next upgrade:
   ```sh
   python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
     --first-boot-done --confirm-write
   ```
   The final upgrade replaces Next and writes the normal `reference/unixnu.toml`
   (default NEXT, Stable remains the baseline fallback).

The first boot is deliberately gated: the skill never marks `--first-boot-done` on its
own, and `install` refuses to upgrade Next without that confirmation.

## 4. WeChat 8.0.81 is part of the build, not a footnote

- `patches/0004-wechat-8.0.81-text-fixups.patch` adds the two `WeChat` rules and the
  explanation comment to the **iPadOS profile's** `payload.text_fixups` (not the
  top-level list, which `profiles.py` overwrites).
- `apply_lab_patches.py` is idempotent and refuses partially-applied or duplicated rules.
- `build` runs `./unixnu payload` after the rules are in `board.toml`, extracts the ADT
  from `payload.img` with `mtype`, checks it against `payload.json`, and runs `strings`
  over it. If `WeChat,16484000…` or `WeChat,16484010…` is absent, the build fails before
  `package`/`install`.
- The remaining MTLB 2.2 / Flutter Impeller requirement is in the runtime (`0100` patch in
  the 219eddb layer and the base runtime built by `./unixnu runtime --init-data`); this
  skill rebuilds the AppleAuthStore 4 KiB layer against that runtime and does not modify
  the WeChat IPA.
- After boot, verify with a captured serial log:
  ```sh
  python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py \
    verify --serial-log /path/to/boot-serial.log
  ```
  Expected: `text-fixup: WeChat+0x16484000 (16 bytes) applied` and
  `text-fixup: WeChat+0x16484010 (12 bytes) applied`; no
  `[opd-index] skipped precheck` / `ls_status=-3`.

## 5. Issue #7 fixes carried by the skill

The skill's `auth` stage and docs address the four external-device findings:

1. **0061 on a fresh Data volume:** the first-time flow uses the baseline kernel and a
   first-boot menu that defaults to STABLE and includes a manually selected one-time
   INIT entry when SHNGROOT was just written; it tells the agent to boot Stable once
   before switching Next. `verify` flags `skipped precheck` / `ls_status=-3` and tells the
   user to boot Stable once. (The kernel patch's hard marker check still exists; the skill
   satisfies it operationally. See `references/troubleshooting.md`.)
2. **Cross-machine kernel/vroot:** the skill always builds locally with a random
   `unique_chip_id`; `package` always includes the freshly extracted
   `kernel-next.macho.vroot` alongside ADT/addon/trust, and `atomic_upgrade_p17.py`
   cold-verifies 6/6.
3. **AppleAuthStore `daemons` directory:** `auth_runtime.py` creates
   `build/runtime-stage/daemons` after the four build scripts and before copying plists.
4. **Clean Build #51.7 base addon lacks launchd cache; CDHash toolchain differences:**
   `auth_runtime.py` detects missing `xpc/launchd.plist(.sig)`, extracts
   `/System/Library/xpc/launchd.plist` from the decrypted OS image, signs it detached at
   4096 bytes with identifier `org.unixnu.wifi.launchd-cache`, and packs it into a
   temporary base addon before merging. `--strict-cdhashes` is opt-in; by default
   signatures/page size are verified and CDHash differences are recorded with a warning
   (cross-toolchain CDHashes can differ while remaining functional, as confirmed in #7).
   `--strict-cdhashes` pins only the four AppleAuthStore reference CDHashes; the merged
   launchd cache CDHash legitimately differs because the clean base has 715 jobs (+3 =
   718) while the maintainer base has 716 (+3 = 719), so it is recorded, not enforced.

## 6. Safety and rollback

Read [`references/safety-redlines.md`](references/safety-redlines.md) before any write.

- Never write `p17` with GPT type `EF00`; the only legal type is `0700` (`unixnu_esp`).
- Never touch `boot_a`, `boot_b`, `abl_*`, `xbl_*`, `sde88`, `persist`, or `userdata`.
- `p16` SHNGROOT writes require `--allow-p16-write` and only happen when `SHNGROOT` magic
  is absent.
- Before every p17 write the skill saves a 512 MiB full backup under
  `~/opd2515-oneclick/backups/`. Restore in ColorOS Root ADB:
  ```sh
  adb -d exec-in "su -c 'dd of=/dev/block/sda17 bs=4M conv=fsync'" \
    < ~/opd2515-oneclick/backups/p17-before-YYYYMMDD-HHMMSS.img
  ```
  Or select `STABLE - iPadOS 27` (baseline fallback) from the boot menu.
- Never publish `state.json`, `unique_chip_id`, runtime addon/trust, ADT, backups, IPSW
  contents or serial logs. They are local-only by design.

## 7. Useful commands and files

```sh
# Show state and the next step without changing anything
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py status --json

# Verify the local bundle and optional serial log
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py verify --serial-log boot.log --json

# Re-run only one host stage, e.g. patches or build
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py patches
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py build --force-build
```

- [`scripts/opd2515_oneclick_install.py`](scripts/opd2515_oneclick_install.py) — stage engine.
- [`scripts/apply_lab_patches.py`](scripts/apply_lab_patches.py) — idempotent patch/WeChat applicator.
- [`scripts/auth_runtime.py`](scripts/auth_runtime.py) — AppleAuthStore build/merge + clean-base launchd helper.
- [`scripts/opd_bridge.py`](scripts/opd_bridge.py) — v0.1.6 optional Mac safe bridge for the `OPD 更新` iPadOS app (signed feed/status/ack, TOFU, `--no-apply`, `--allow-reapply`).
- [`references/safety-redlines.md`](references/safety-redlines.md) — non-negotiable gates.
- [`references/troubleshooting.md`](references/troubleshooting.md) — failure playbook.
- [`references/first-time-p16.md`](references/first-time-p16.md) — p16 creation and BL-unlock boundary.
- Release docs: [INSTALL_FROM_ZERO.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/INSTALL_FROM_ZERO.md),
  [AGENT_README.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/AGENT_README.md),
  [docs/wechat-8.0.81.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/wechat-8.0.81.md),
  [docs/tablet-updater.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/tablet-updater.md).

## 8. Tablet updater (v0.1.6)

> **SHELVED from the next release:** this optional path requires a Mac bridge and ColorOS
> ADB to write p17; single-device update is not implemented. Do not use or recommend it.
> The commands and boundaries below are frozen v0.1.6 historical material for audit only.

The optional `OPD 更新` iPadOS app (`org.unixnu.opdupdate`, version `0.1.6`, build `1`) plus
[`scripts/opd_bridge.py`](scripts/opd_bridge.py) let the owner confirm a Next update from the
tablet. The app only verifies a signed manifest and calls `opd-debugd` `/v1/hwinfo` and
`/v1/power`; **the app never writes p17**. The Mac bridge keeps the six-file bundle local and
replays the audited one-click engine after a valid acknowledgement and ColorOS readiness
checks. Full user guide, security model and troubleshooting:
[docs/tablet-updater.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/tablet-updater.md).

### Commands

```sh
# 1) Build/validate the six-file package only: do NOT pass --confirm-write.
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw

# 2) Read-only bridge preflight (state + package hashes + P-256 key; no server, no write).
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --state-dir ~/opd2515-oneclick --check

# 3) Dry-run rehearsal: ack returns dry_run=true / reboot=false; no ADB, no write, no reboot.
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --state-dir ~/opd2515-oneclick --no-apply

# 4) Real mode: waits for the app ack + ColorOS ADB, then backs up p17, writes NEXT, 6/6 cold read.
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --state-dir ~/opd2515-oneclick

# 5) Replay the same already-applied package (backup/write/readback again; still gated).
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --allow-reapply
```

Other options: `--work`, `--host`, `--port`, `--advertise-host`, `--serial`, `--min-battery`,
`--ack-timeout`, `--apply-timeout`, `--poll`, `--notes-file`, `--release`, `--reset-token`,
`--json` (with `--check`). Defaults: state dir `~/opd2515-oneclick`, bind `0.0.0.0:8787`,
min battery 30%, ack timeout 900 s, apply timeout 1800 s, poll 2.0 s. Exit codes: 0 ok,
2 usage/config, 3 refused state/package/safety, 4 HTTP bind/startup.

### Security model (summary)

- The bridge uses a 32-character random URL token (`secrets.token_urlsafe(24)`, stored in
  `<state-dir>/bridge/token`, mode 0600) and an
  ECDSA P-256 key under `<state-dir>/bridge/identity/`; only `feed.json`, `status` and `ack`
  are served. ADT/vroot/addon/trustcache/toml bytes, debugd tokens, private keys and backups
  are never served. Wrong/missing token → 404; wrong app → 403; wrong feed/bundle → 409.
- The feed is signed (`ecdsa-p256-sha256-der`, raw 65-byte X9.63 public key); the app verifies
  it with Security.framework and pins the key per `scheme://host:port` after the user compares
  the `XXXX-XXXX-XXXX-XXXX` fingerprint on first contact. A changed key is rejected until the
  user resets pairing.
- The app only calls debugd `/v1/hwinfo` (read-only) and `/v1/power` (`{"mode":"android"}`) —
  and `/v1/power` only after an HTTP 200 ack with `ok=true`, `reboot=true`, `dry_run=false`.
  It has no `/v1/exec` or `/v1/fs/write` path and embeds no token.
- Real apply requires: valid ack (bound to current `feed_id` + `bundle_sha256`, app id
  `org.unixnu.opdupdate`), device readiness (ColorOS ADB, `sys.boot_completed=1`,
  OPD2515/OP6548L1, root, battery ≥ `--min-battery`), package re-validation, `flock` apply
  lock, and the existing one-click gates (BL, p17 type 0700, preflight, local dry-run, p17
  backup, atomic Next write, 6/6 cold read + full readback). Stable is never written.
- `--force-install` is bridge-only: it bypasses the engine's "install already done" skip but
  still requires `--confirm-write`, a completed package, device gates, backup and readback.
  Without it the normal skip behaviour is unchanged. First-time flows additionally require
  `first_boot_done` / completed Next install.
- Transport is plain LAN HTTP for a **trusted home network only** (no TLS, no multi-user
  auth); keep the port off the internet and do not share the token URL. See
  [SECURITY.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/SECURITY.md).

### Boundaries

- **On-device `--no-apply` rehearsal passed (2026-12-31):** on the maintainer OPD2515 /
  iPadOS 27.0.1 (24A446), the IPA was installed and launched; after allowing the iOS local
  network permission and tapping 保存并检查 again, the signed feed and TOFU fingerprint
  matched the bridge, hwinfo showed kernel `a37fbc5a-wakeindex02` and 73% charging, and the
  dry-run confirmation produced `/status` `phase=dry_run` / `dry_run=true` /
  `can_apply=false` with no reboot, no ADB/installer call and no p17 write. Typing the URL
  first requires dismissing the keyboard with 完成 before tapping 保存并检查.
- **Real chain not yet hardware-verified:** ack → reboot to ColorOS → automatic host write →
  manual boot to iPadOS NEXT has not been executed on hardware in this release round. Host
  tests, a real six-file package dry-run and the on-device `--no-apply` rehearsal are the
  evidence; treat the first real run as supervised maintenance with a p17 backup and logs.
- **Manual boot menu:** after the host writes p17, a person must hold Vol-Up+Power and choose
  `iPadOS 27 → NEXT`. The bridge cannot select the boot entry.
- **App is not self-updating**, does not replace AppSyncProbe, and cannot perform first-time
  p16/p17 installation. BL unlock and p16 creation remain manual. The maintainer device's
  p17 was not written for v0.1.6 (only the app was installed for the dry-run) and still runs
  v0.1.1 + 219eddb + WeChat-fix ADT (p17 `7ec6ac0d…`).

## 9. Status and honesty

- Host-side tests, patch application, configuration toggles, WeChat rule checks, dry-runs
  and the release verifier are covered by `tests/` in this repository/release.
- v0.1.6 adds host and offline coverage for the tablet updater: app shared
  crypto/feed/TOFU/power-gate self-test (**143 checks**), `tests/test_opd_bridge.py`
  (**68 tests**), `tests/test_opd_update_ipa.py` (**25 tests**) and `--force-install` tests
  in `tests/test_oneclick_install.py` (**25 tests**) — **230 host tests in total**. A real
  six-file demo package passed upstream `atomic_upgrade_p17.py --slot next --dry-run`;
  `opd_bridge.py --check` and the signed HTTP feed verified. The on-device `--no-apply`
  rehearsal passed on 2026-12-31 (no reboot, no p17 write); the real app-confirm → reboot →
  auto-write chain is **not** hardware-verified. See `docs/tablet-updater.md` for the
  verification table.
- A complete second-device/IPSW end-to-end run of this skill is **not yet claimed** as
  hardware-verified in v0.1.6; the underlying install/upgrade commands and WeChat ADT are
  independently verified from v0.1.1/v0.1.4. Treat the first real run as a supervised
  maintenance operation, keep the p17 backup, and report blockers with logs.
