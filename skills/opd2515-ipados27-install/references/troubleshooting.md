# Troubleshooting playbook

Stage logs live in `~/opd2515-oneclick-r3/logs/<stage>.log`; state is
`~/opd2515-oneclick-r3/state.json`. Run `... status` to see the next stage. Never edit state
to skip a safety gate.

## Bootstrap / host

| Symptom | Cause / fix |
|---|---|
| `release version ... != skill version` | Skill and release must be the same version. Use the `v0.1.6.3` revision `-r3` tarball or its standalone skill zip. |
| License or revision mismatch | Get both r3 files from the same release. Check their SHA-256 sidecars. Use new work and state directories. Keep earlier backups and do not edit the license or manifest. |
| `flasher checkout ... != 固定提交` | Use a fresh `--state-dir` (or fresh `--flasher-dir`); the skill pins `f87ae55a6fc3d476d13d2828f30e204149156407`. |
| `flasher ... SHA-256 与固定值不符` | Do not use a modified flasher; re-clone the pinned commit. |
| `workspace ... 非空且不是 Board 工作区` | Use a new empty `--work` directory or an existing Build #51.7 workspace. |
| Doctor says missing tools | Follow INSTALL_FROM_ZERO §2.2 / upstream `BUILD_FROM_SOURCE.md`: Xcode, Homebrew `python@3.12 llvm lld zstd mtools dtc cmake unifdef android-platform-tools ipsw bison glslang shaderc spirv-tools meson ninja`, and `rustup toolchain install 1.98.0 --profile minimal --component rust-src`. |
| Doctor says Rust 1.98.0 missing | `rustup toolchain install 1.98.0 --profile minimal --component rust-src`; the skill adds rustup's cargo path to `PATH` automatically. |
| Disk free warning | Need ≥ 55 GiB minimum; ≥ 120 GiB recommended (IPSW decryption + two kernel builds + SHNGROOT + p17 backups). |

## Device / p16 / p17

| Symptom | Cause / fix |
|---|---|
| ADB not found / `adb get-state` fails | Boot the tablet back to **ColorOS**, enable USB debugging, authorize the Mac. The device must be in Android for all writes. |
| `p16 'unixnu' 分区` missing | BL unlock and p16 creation are manual prerequisites. Follow [first-time-p16.md](first-time-p16.md) and INSTALL_FROM_ZERO §3.3. The skill stops cleanly; rerun after p16 exists. |
| `p17 GPT type` / EF00 refusal | Never override. Inspect `sgdisk --info=17 /dev/block/sda` in ColorOS; EF00 is a hard stop. Restore the GPT backup if needed. |
| `p16 空间不足` / headroom | Choose a smaller `--data-gib` (256 GB: 128/96/64) that fits p16 minus the 512 MiB p17 reserve, or recreate p16 per INSTALL §3.3. |
| Battery below 50% | Charge to ≥ 50% before `prepare`/writes. |

## Firmware / pins / build

| Symptom | Cause / fix |
|---|---|
| `gen80900_zap.mbn` or other pin mismatch | The skill automatically aligns `gpu-firmware.pins`, `wifi-bdf.pins`, `video-firmware.pins`, and `sensors-registry.pins` to the owner's own extracted blobs (backups in `backups/pins-original/`). If a file is missing, rerun `extract_vendor_fw.py --mode build`. Different ColorOS minor versions legitimately ship different signed blobs. |
| `build-shngroot` fails / disk full | SHNGROOT is ~14.67 GiB plus the decrypted IPSW (~25 GiB) and build trees. Free disk and use `--until baseline --force-baseline` to retry. |
| `runtime --init-data` fails | Check the log; the skill always restores `board.toml` to `enabled=false` and removes its temporary AdrenoMetal entry. Common causes: missing Rust 1.98.0, missing Xcode SDKs, missing `patches/mesa`, wrong IPSW build. Fix and rerun `runtime --force-runtime`. |
| Kernel marker missing | Ensure `0001`, `0056`–`0061`, and `KeyStoreProbe-bootargs.diff` applied. Rerun `patches --force-patches` then `build --force-build`. Never hand-edit files and skip `series`. |
| `ADT rule mismatch` | Hard safety failure. Check `board.toml` has 23 unique rules (19 baseline, two fullscreen, two WeChat) in `[os_overrides."ipados-27.0.1-24A446".payload].text_fixups` (not the top-level list). Run `patches --force-patches`, then `build --force-build`. |

## Auth runtime (issue #7)

| Symptom | Cause / fix |
|---|---|
| `base addon has no xpc/launchd.plist(.sig)` | Fixed by `auth_runtime.py`: it mounts the decrypted `24A446` OS image read-only, extracts `/System/Library/xpc/launchd.plist`, signs it at 4096-byte pages with identifier `org.unixnu.wifi.launchd-cache`, and packs it into a temporary base addon. Check `~/opd2515-oneclick-r3/logs/auth.log`. |
| `AppleAuthStore CDHash ... [DIFF]` | Expected on a different Xcode/toolchain (issue #7). Verify `codesign --verify --strict` and `Page size=4096`; the merged runtime is used and the JSON records `verified_auth_cdhashes_match=false`. Add `--strict-cdhashes` only if you need byte-identical reference AppleAuthStore CDHashes. |
| `launchd cache CDHash` differs | Expected when the base addon's launchd job count differs (clean Build #51.7 base: 715 + 3 = 718; maintainer base with `opd-debugd`: 716 + 3 = 719). This is recorded as `verified_launchd_cdhash_match=false` and never fails `--strict-cdhashes`; verify the merged launchd plist signature and job count instead. |
| `AppleAuthStore` build fails at daemon plist copy | The helper creates `build/runtime-stage/daemons` after `build-sapd.py` and before copying plists; if you run upstream commands manually, reproduce that order. |
| `fetch-fp-engines` / `fetch-aoskit` download failure | Network/upstream availability issue. Rerun `auth --force-auth`; inspect the log. These artifacts are fetched at build time, not shipped. |

## First boot and issue #7 marker

| Symptom | Cause / fix |
|---|---|
| `[opd-index] skipped precheck` and/or `ls_status=-3`; SpringBoard crash loop | The Data volume has no `/private/var/ngpu/ls-store-rebuilt-4` marker. On a baseline menu with a verified fallback, boot **STABLE - iPadOS 27** once (baseline appsync=0) to initialize it, then reboot and select NEXT. On a fresh first-time install, use the INIT/STABLE first-boot menu described in SKILL.md; never switch to NEXT before Stable has booted. |
| First boot after fresh p16 shows `device is not ready` / `errno 16` | The blank SHNGDATA region was not initialized with `data-reset=1`. Use the one-time `INIT` entry (first-time flow with freshly written SHNGROOT); do not set `data-reset=1` again after Data is initialized. |
| Boot menu lands on NEXT unexpectedly | The baseline kit uses `unixnu-first-boot.toml` (default STABLE; INIT is a manually selected one-time entry only when SHNGROOT was just written). If you restored a normal `reference/unixnu.toml`, select STABLE manually once before NEXT. After the final upgrade, the normal menu (default NEXT) is written. |
| Serial log has no `text-fixup: WeChat+...` lines | Confirm you booted **NEXT**, not Stable baseline, and that the installed ADT is the one built with `0004`. Run `verify --serial-log <log>`; re-check `build`/`package` logs; reinstall the Next bundle if needed. |

## Package / install

| Symptom | Cause / fix |
|---|---|
| `esp-update 未通过 atomic_upgrade_p17 --dry-run` | Re-run `package --force-package`; check all 6 files and `SHA256SUMS.txt`, especially `kernel-next.macho.vroot` (extracted from the local payload). |
| `p17 backup size abnormal` | Backup must be ~512 MiB; check `/data/local/tmp` free space and USB stability, then rerun. Never proceed without a verified backup. |
| `validate_upgrade_dir` or `unixnu.toml` rejection | The package uses the verified single or dual NEXT template for the detected menu layout; do not substitute a modified toml with Boot Guard keys, `fb-10bit=1`, or args ≥ 1020 bytes. |
| Full-disk p17 readback hash differs from a previous device hash | Expected on FAT metadata/timestamps and across devices. The authoritative checks are the upstream 6/6 cold-read matches and `IDENTITY.BIN` unchanged, plus your own backup hash. |
| First-time `setup_dualboot_p17` says `PHASE 1 COMPLETE (REBOOT REQUIRED)` | Run `adb reboot`; after ColorOS returns, rerun `run --confirm-write`. The skill resumes Phase 2 with `--skip-partition --format-p17`. |
| `等待首次启动完成` | Finish the INIT/STABLE boot and return to ColorOS, then run `run --first-boot-done --confirm-write`. This is intentional. |

## Rollback

- **Menu fallback (existing p17):** choose `STABLE - iPadOS 27`; Stable is the untouched
  baseline and does not have the final Next kernel/runtime/ADT.
- **Restore existing p17:** in ColorOS Root ADB, write the latest
  `backups/p17-before-*.img` to `/dev/block/sda17` with a full readback.
- **Remove first-time dual boot:** use the upstream `rollback_factory.py` with the
  verified device backup directory (`backups/device/`); read its dry-run first.
- Do not use `data-reset=1` or reformat p16 as a routine rollback.


## Installer r3 and single-version devices

Use `inspect-menu --image <local-p17.img>` to check the backup. A single menu with
zero or five Stable files is supported. Partial sets, unknown options and entries
pointing to missing files require manual review. Do not select INIT to repair an
existing installation. When no STABLE entry exists, use Normal Boot to return
to ColorOS and check the owner’s backup. Keep older state directories for recovery
and use fresh work and state directories with r3.
