# 商店 Phase 2 脱敏证据摘要

对应 [商店 Phase 2 实测](store-phase2.md) 与 [p17 持久化记录](p17-persist.md)。以下为脱敏后的状态记录，不含账号、邮箱、密码、令牌、Cookie、`store_guid` 具体值、ECID、序列号、完整串口日志或设备专属路径。本仓库采用白名单 `.gitignore`，因此以 Markdown 代码块保存机读记录。

> 2026-12-30 后续：v0.1.1 已重建 172 补丁内核（`02486c97…`），恢复 v0.1.0 丢失的唤醒与索引修复；5 文件 Next 更新包已通过上游 dry-run，但机主选择暂不写入设备。本记录中的 p17 `930f40c5…` 与内核 `a37fbc5a-8c066d76` 仍是当前设备状态。

```json
{
  "record": "OPD2515 App Store Phase 2",
  "recorded_at": "2026-12-30T03:05:00+08:00",
  "environment": {
    "device": "OPPO Pad Mini (OPD2515, SM8845P)",
    "os": "iPadOS 27.0.1 (24A446)",
    "boot": "initial tests: RAM-only fastboot boot; later persisted to the p17 Next slot and verified on a boot=esp boot",
    "kernel_build_id": "a37fbc5a-8c066d76"
  },
  "fix": {
    "default_mode": "guid",
    "config_path": "/private/var/db/unixnu-auth/store_align.txt",
    "upstream_pr": "https://github.com/UniXNU/AppleAuthStore/pull/13",
    "upstream_commit": "b96fad00b9602751b8286436c9f55a594b0659a7",
    "device_branch": "https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2",
    "device_branch_commit": "808f30363e053c0cc85ffdbd89b9cb2bf82c053b",
    "summary": "Align AMSDevice.deviceGUID, AMSDevice.uniqueDeviceId, and SSDevice.uniqueDeviceIdentifier with unixnu-anisetted's persistent 12-hex store_guid."
  },
  "baseline": {
    "mode": "stock iOS session (no GUID alignment)",
    "result": "post-auth buyProduct retry returned HTTP 500; AMSErrorDomain 301; install coordinator cancelled before download"
  },
  "results": [
    {
      "app": "QQ Music",
      "bundle_id": "com.tencent.QQMusic",
      "adam_id": "414603431",
      "mode": "guid,dt,ua (optional experimental)",
      "purchase": "HTTP 200; AMSPurchaseTask Purchase completed successfully",
      "package": "428229971 bytes universal IPA",
      "download_install": "AppInstallDownloadTask completing with success; installd Install (Placeholder) and Install (New) Success; Finished progress with reason: Install complete",
      "sinf": "SC_Info/QQMusic.sinf present",
      "launch": "owner confirmed opens and plays normally; process, two widget extensions and ODR assets running; no crash report"
    },
    {
      "app": "Douyin",
      "bundle_id": "com.ss.iphone.ugc.Aweme",
      "adam_id": "1142110895",
      "mode": "guid (default)",
      "purchase": "completed",
      "download_install": "install succeeded; installd Install (New) Success at 02:28:35",
      "launch": "runs; audio normal; video picture stutters (video rendering path; Honor of Kings reaches 120 FPS on the same device)"
    },
    {
      "app": "WeChat",
      "bundle_id": "com.tencent.xin",
      "adam_id": "414478124",
      "mode": "guid (default)",
      "purchase": "HTTP 200; Authentication finished (success: 1); retry buyProduct HTTP 200",
      "package": "902875570 bytes universal IPA",
      "download_install": "install succeeded at 02:28:02; installd Install (New) Success; SC_Info/WeChat.sinf present",
      "launch": "crashes on launch: EXC_BAD_ACCESS / SIGSEGV on main thread through -[UINavigationController initWithRootViewController:]; three crash reports; not the store/install chain"
    },
    {
      "app": "Honor of Kings",
      "bundle_id": "com.tencent.smoba",
      "adam_id": "989673964",
      "mode": "guid (default)",
      "purchase": "completed",
      "download_install": "install succeeded at 02:29:37; installd Install (New) Success",
      "launch": "owner reports perfect 120 FPS smooth gameplay; game process was running and no smoba crash report was present"
    }
  ],
  "experimental_dt_ua_control": {
    "mode": "guid,dt,ua",
    "observations": [
      "02:20:23 Authentication finished (success: 1); retry buyProduct returned HTTP 200 (previously 500)",
      "Honor of Kings and WeChat received MZCommerce.OsIncompatible from MZBuy",
      "QQ Music succeeded end-to-end (see results)"
    ]
  },
  "other_observations": [
    "Silent AMSVerifyCredentialsTask sometimes returned HTTP 429/301; interactive purchase authentication still succeeded during the RAM test, and the persistent boot reached a successful credential verification at 03:01:00.",
    "Some installs logged 'Writing receipt failed' and ASDServerErrorDomain Code=5002 while installation completed; receipt persistence/updates need separate verification.",
    "p17 Next slot was updated and booted persistently (boot=esp): login session and installed apps were retained. A new App Store download after reboot and long-term multi-boot stability were not re-tested."
  ],
  "privacy": "Sanitized record only: no account IDs, emails, passwords, tokens, cookies, store_guid value, ECID, serial, or complete serial/raw logs.",
  "owner_confirmed": {
    "date": "2026-12-30",
    "login": "Apple ID sign-in and two-factor authentication completed in Settings and App Store; App Store could fetch/download apps",
    "gaming": "Honor of Kings runs at 120 FPS smoothly",
    "scope": "free apps only; paid purchases, subscriptions and in-app purchases were not tested"
  },
  "persistence": {
    "date": "2026-12-30",
    "p17_before_sha256": "75b4e7a2fd2f88dc75ee71bd16e878f068d482ab43ebde90e1d8b7b27fbd5ab1",
    "p17_after_sha256": "930f40c54674d2940206a5c8381b5602983722accae9c8bfdf3f8ccfa2bad04c",
    "changed_files": [
      "EFI/UniXNU/Payloads/kernel-next.macho",
      "EFI/UniXNU/Payloads/kernel-next.macho.gpuaddon",
      "EFI/UniXNU/Payloads/kernel-next.macho.trustcache"
    ],
    "kernel_sha256": "07d7eb0910f7959481413886c90d96cd692faa454976556c362996fd25d8b9a5",
    "phase2_addon_sha256": "2174b0e027ed4c5562d3d1e864a31558f6dc178e89e8294908f1fd9e2b802fa6",
    "phase2_trust_sha256": "fd4dfc5f910a0d798a6dfea07302cbe5b27c330df002a5373476996db067a7e7",
    "write_extents": 69,
    "write_bytes": 124448768,
    "full_readback_verified": true,
    "stable_byte_identical": true,
    "other_files_byte_identical": true,
    "post_boot": {
      "verified_at": "2026-12-30T03:04:00+08:00",
      "boot": "esp",
      "kernel_build_id": "a37fbc5a-8c066d76",
      "store_align": "guid",
      "store_alignment_mode": "0x1",
      "aligned_services": [
        "amsengagementd",
        "itunesstored",
        "appstored",
        "accountsd",
        "AppStore",
        "storekitd"
      ],
      "account_session": "active; credential verification succeeded at 03:01:00 after one transient initial 301; purchase history loaded",
      "installed_apps_preserved": [
        "QQ Music",
        "WeChat",
        "Douyin",
        "Honor of Kings",
        "AppSyncProbe"
      ],
      "honor_of_kings_process_running": true,
      "wechat_launch_crash_still_reproduced": true,
      "post_reboot_new_download_tested": false
    }
  }
}
```
