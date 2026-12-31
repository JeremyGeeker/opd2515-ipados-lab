# BL unlock and p16 first-time boundary

The one-click skill deliberately does **not** automate two device-specific, irreversible
steps:

1. **Bootloader unlock / GBL / Root.** Follow the original project's
   `UNLOCK_AND_ROOT_GUIDE.md` for your exact ColorOS version and hardware. This skill
   ships no unlock tools, downgrade ROMs or vendor firmware.
2. **Creating the p16 `unixnu` partition.** This requires backing up the GPT, planning a
   new partition layout, online-shrinking Android `userdata` (F2FS), committing the GPT
   with readback, and rebooting. It is documented step-by-step in the release's
   [INSTALL_FROM_ZERO.md §3.3](https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/INSTALL_FROM_ZERO.md) with the exact commands and
   safety gates.

The skill stops in `prepare` with a clear message when p16 is missing. After you complete
INSTALL §3.3 (and §3.4 checks), rerun the same `run` command; the skill detects p16 and
continues automatically.

## Preconditions before running the p16 workflow

- Device is OPD2515 / OP6548L1, bootloader unlocked, ColorOS Root ADB available.
- Full Android data backup (p16 creation shrinks `userdata`).
- Battery ≥ 50%, stable USB cable.
- Read INSTALL_FROM_ZERO §3.2 (hard gates) and §3.3 completely, including the GPT backup,
  F2FS shrink, two-phase GPT commit, and post-reboot verification commands.
- Choose the p16 size for your storage SKU:
  - 512 GB: Data seed `306 GiB`, p16 `328 GiB`.
  - 256 GB: Data seed `128` / `96` / `64 GiB`, p16 `150` / `118` / `86 GiB`.
  The skill's `prepare` checks the actual p16 headroom and picks a compatible `data_gib`
  (or honors `--data-gib`).

## What the skill does after p16 exists

- If p17 is absent, it enters the first-time flow: builds the Build #51.7 baseline,
  builds SHNGROOT v2 if p16 has no `SHNGROOT` magic, writes it only with
  `--allow-p16-write`, creates p17 (`0700`, 512 MiB), and installs the baseline
  Stable/Next pair with a safe first-boot menu.
- After the mandatory INIT/STABLE first boot, a second invocation with
  `--first-boot-done --confirm-write` upgrades only Next to the final 172-patch kernel +
  AppleAuthStore runtime + fullscreen and WeChat ADT + matching vroot.

Do not run the upstream p16 commands and the skill concurrently. Do not reuse another
device's `IDENTITY.BIN`, SHNGROOT seed, ADT or runtime.
