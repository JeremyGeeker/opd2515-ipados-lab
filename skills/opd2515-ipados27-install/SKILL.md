---
name: opd2515-ipados27-install
description: >-
  Install or upgrade iPadOS 27.0.1 (24A446) on OPPO Pad Mini (OPD2515 / OP6548L1)
  from an Apple Silicon Mac. Build the 172-patch kernel, ag01 audio and GLES
  changes, runtime and ADT locally. Verify the fullscreen and WeChat 8.0.81
  rules before a supervised Next upgrade with p17 backup and readback.
---

# OPD2515 iPadOS 27 One-Click Install (v0.1.6.3)

This r3 installer's original code and documentation are for
[noncommercial use only](references/license.md). Do not use them for paid
installation or other commercial services. Upstream components and earlier
releases retain their original licenses. The installer checks the r3
revision and `LicenseRef-OPD2515-NC-1.0` in both release manifests.
An existing r2 installation needs no device update for this revision.

Use the [source release](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3).
This release contains no prebuilt kernel or updater IPA. The installer builds on the Mac.
Use fresh `--state-dir` and `--work` directories when changing versions. Keep the previous
directories and backups for recovery.

**Installer revision r3.** Use the `-r3` source archive or the matching standalone ZIP.
The final ag01 NEXT profile includes the Aweme-only A829 plugin and both motion nodes.
Keep first boot on the original Stable path. Never flash a RAM image.
The auth stage builds the plugin using pinned NativeMetal-A829 and Mesa sources.
Check the [Mac prerequisites](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/tools/nt04/driver/README.md)
first. To use local repositories pass `--a829-repo` and `--mesa-repo`, or set
`A829_REPO` and `MESA_REPO`. A locally built `NMAdrenoMetal.bundle` can instead
be provided via `--aweme-bundle` or `AWEME_BUNDLE`. Verify all 99 or 101 entries (base inventory plus three plugin files), the
matching module, and both ADT nodes. Block the upgrade if the checks fail.

The second-level boot title is exactly `iPad OS - v0.1.6.3`. Its internal ID is
`ipados-next`. To inspect a complete 512 MiB backup locally, with mtools installed:

```sh
python3 scripts/opd2515_oneclick_install.py inspect-menu --image /path/to/p17.img
```

- Single-menu upgrades keep one iPadOS entry whether the five Stable files are absent
  (11 total) or still present (16 total). Dual-menu upgrades keep STABLE and its files.
- The offline package uses the single menu. At install time the actual backup determines
  the layout. A dual upgrade uses a separately validated temporary bundle.
- Stop on custom settings, incomplete files or a dangling Stable entry. Retain the
  backup and review any customizations with the owner. Never force the default template
  onto an unrecognized partition. The upgrade does not delete Stable files.

## 0. Scope and preconditions

**0→1 boundary (read this first).**

- **Included in automation:** release/workspace bootstrap, Build #51.7 patch application,
  lab patches (`0001`–`0003` semantics; `0056`–`0061`), WeChat fixup `0004`, fullscreen, ag01 drivers, firmware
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
- Keep the locally built kernel, ADT, vroot and extracted runtime together for this device.
  The kernel digest in the manifest identifies the tested build only.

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
- `run` is resumable. State, logs and backups live under `~/opd2515-oneclick-r3/`
  (`--state-dir`), and the workspace defaults to `~/opd2515-work-r3` (`--work`).
- Before writing p17 the script runs upstream `preflight_check.py`, backs up the whole
  512 MiB p17 to `backups/p17-before-*.img`, runs `atomic_upgrade_p17.py --slot next`
  (6/6 cold-read verification, `IDENTITY.BIN` unchanged) and records a full p17 readback.
  **Stable is never written** on the upgrade path.

### Installing the standalone skill (hand to another agent)

The release also attaches `opd2515-ipados27-install-skill-0.1.6.3-r3.zip`. Unzip it and give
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
| `patches` | Apply `0001`, `0002`, XNU `0056`–`0061` + `series`, `KeyStoreProbe-bootargs.diff`, WeChat `0004`, fullscreen and the four ag01 driver patches, then the two motion nodes | none |
| `build` | `./unixnu kernel` (172 patches) + `./unixnu payload`; verify 22 markers, extract ADT + vroot and compare all 23 rules with the profile, check the two motion HID nodes | none |
| `auth` | Clone `AppleAuthStore@808f303`; build 4 KiB stage (correct `mkdir daemons` order); fetch FP engines; extract `GKCentralCache.momd`; add launchd plist to a clean base addon; run `tools/build_auth_runtime.py`, build and verify the Aweme driver and its matching module | none |
| `package` | Build 6-file `esp-update` (kernel, ADT, **vroot**, addon, trustcache, versioned menu) + `SHA256SUMS.txt`; upstream dry-run | none |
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
     --confirm-write
   ```
   - If p16 has no SHNGROOT, confirm backups and obtain the device owner's explicit approval
     before adding `--allow-p16-write` to this command. The skill builds and writes SHNGROOT v2, then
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
   The final upgrade replaces Next and writes the local copy of the menu
   (single NEXT entry, Stable files kept offline, INIT removed).

The first boot is deliberately gated: the skill never marks `--first-boot-done` on its
own, and `install` refuses to upgrade Next without that confirmation.

## 4. Fullscreen, WeChat 8.0.81 and ag01

- `patches/0004-wechat-8.0.81-text-fixups.patch` adds two WeChat rules to the iPadOS
  profile in `board.toml`. Apply `patches/fullscreen/auto-canvas-24A446.patch` next.
  The resulting array has 19 original rules, two fullscreen rules and two WeChat rules.
  A workspace with only 21 rules is an intermediate state. Never install it as this version.
- `apply_lab_patches.py` also applies the three patches in `patches/audio-ram` in order
  followed by `patches/ag01/04-gles01.patch`. It checks driver file hashes and refuses
  incomplete or duplicate rules.
- `build` extracts the ADT from `payload.img` and compares the complete ordered rule list
  with the iPadOS profile. A mismatch stops the build before packaging.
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
- Before a NEXT upgrade save and verify the private p17 backup. If the boot menu
  still has STABLE, that entry provides a fallback. On single-menu devices use
  Normal Boot → ColorOS, then check the matching device backup and partition layout
  before any supervised restore. Never restore an image from another device.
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
- [`references/safety-redlines.md`](references/safety-redlines.md) — non-negotiable gates.
- [`references/troubleshooting.md`](references/troubleshooting.md) — failure playbook.
- [`references/first-time-p16.md`](references/first-time-p16.md) — p16 creation and BL-unlock boundary.
- Release docs: [INSTALL_FROM_ZERO.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/INSTALL_FROM_ZERO.md),
  [AGENT_README.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/AGENT_README.md),
  [docs/wechat-8.0.81.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/wechat-8.0.81.md),
  [docs/tablet-updater.md](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/tablet-updater.md).


## 8. Hardware checks and limits

The 0.1.6.3 onboard profile was tested on one OPD2515. Douyin playback worked after
switching videos and relaunching. After adding the sensor nodes both capabilities
were true and Core Motion delivered 24 new samples per sensor in four seconds.
The first unplugged v0.1.6.2 boot separately verified Bilibili and Honor of Kings at 840 × 1260 points,
touch, WeChat navigation and internal recording through screen-off and wake.
A second unplugged boot verified the single menu and Bilibili and WeChat.
A separate title-only change, full readback and third unplugged boot confirmed the
complete `iPad OS - v0.1.6.2` label and a usable desktop. These were supervised
device operations. The r3 automated write path and installation on a second
blank device still need end-to-end hardware testing. The historical OPD Update
app and bridge are archived.
