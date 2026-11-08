Taslak 4.4.2 (2026-11-01, hiçbir sürüme girmedi) bu klasörde --v44-build olarak kısa süre çalıştırılmıştı.
Yaptıkları: data/v44_manifest.json'u değiştirdi (Zhou2020 "pending", manifest edf94f7f98a3, önceden yazılmış "20 complete subjects"
iddiası), Zhou2020'nin 3 stage marker'ını sildi ve kilitli checkpoint'in bir kopyasını
checkpoint_v3_4_Zhou2020_sensorimotor_21_6a8ba3abc6_locked_v440.npz adıyla bıraktı.

2026-11-08 geri yükleme (Claude ile):
- data/v44_manifest.json <- reference/v4.4.0/v44_manifest.json (kilitli manifest e7651fe14ccc, bayt bayt aynı)
- results/logs/stage_markers/E__Zhou2020_rep{1,2,3}_poolc_C.json <- ProjectEEG_v4.4.0_results.zip
- İki Zhou2020 checkpoint'inin SHA-256'sı kilitli manifestteki ile aynı: cf27fde6...b266 (veri bozulmamış)
- Taslağın değiştirdiği manifest bu klasörde: v44_manifest.json (draft442)
- Loglar (run.log, poolc_build.log, warnings.log) olduğu gibi bırakıldı; taslağın çalıştığının kaydı olarak duruyorlar.
