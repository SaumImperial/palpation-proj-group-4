# References used by the analysis

Methods applied in module C (`api/patterns.py`, `api/ml.py`) and where each
one is used. DOIs were checked on 26 November 2026; two marked † were taken
from secondary listings.

## Clinical breast examination: patterns, pressure, coverage

- Saslow D. et al. (2004) Clinical breast examination: practical recommendations for optimizing performance and reporting. *CA Cancer J Clin* 54(6):327–344. doi:10.3322/canjclin.54.6.327 — vertical-strip, concentric-circle and radial patterns; three pressure levels; quadrants. *Used for:* region scheme, pattern families, pressure bands.
- McDonald S., Saslow D., Alciati M.H. (2004) Performance and reporting of clinical breast examination: a review of the literature. *CA Cancer J Clin* 54(6):345–361. doi:10.3322/canjclin.54.6.345 — evidence on pattern, pressure, duration.
- Barton M.B., Harris R., Fletcher S.W. (1999) Does this patient have breast cancer? The screening clinical breast examination: should it be done? How? *JAMA* 282(13):1270–1280. doi:10.1001/jama.282.13.1270 — technique components linked to accuracy (pattern, pressure levels, circular motion, duration).
- Saunders K.J., Pilgrim C.A., Pennypacker H.S. (1986) Increased proficiency of search in breast self-examination. *Cancer* 58(11):2531–2537. — vertical strip gives the best coverage. *Used for:* why coverage and strip score matter.
- Atkins E. et al. (1991) Relative effectiveness of methods of breast self-examination. *J Behav Med* 14(4):357–367. doi:10.1007/BF00845112 — coverage and detection per pattern.
- Laufer S. et al. (2017) Rescuing the clinical breast examination: advances in classifying technique and assessing physician competency. *Ann Surg* 266(6):1069–1074. doi:10.1097/SLA.0000000000002024 — sensor-enabled models; technique classes (vertical strip, circular, piano fingers) predict accuracy; force thresholds.
- Azari D.P. et al. (2016) Evaluation of simulated clinical breast exam motion patterns using marker-less video tracking. *Hum Factors* 58(3):427–440. doi:10.1177/0018720815613919 — time pressing / searching, area covered, distance explored. *Used for:* coverage and path-length style features.
- Pugh C.M. et al. (2008) A simulation-based assessment of clinical breast examination technique. *Am J Surg* 195(6):874–880. doi:10.1016/j.amjsurg.2007.10.018 † — time, sensors touched, maximum pressure from a sensorised model.
- Lohani K.R. et al. (2021) "Dial of a clock" search pattern for clinical breast examination. *J Surg Res* 260:10–19. — clock-sector search pattern (cited by Ding 2023).

## Motion analysis and skill assessment

- Datta V., Mackay S., Mandalia M., Darzi A. (2001) The use of electromagnetic motion tracking analysis to objectively measure open surgical skill in the laboratory-based model. *J Am Coll Surg* 193(5):479–485. doi:10.1016/S1072-7515(01)01041-9 — ICSAD: path length, number of movements, time from an electromagnetic tracker. *Used for:* path length and speed per part.
- Mason J.D. et al. (2013) Is motion analysis a valid tool for assessing laparoscopic skill? *Surg Endosc* 27(5):1468–1477. doi:10.1007/s00464-012-2631-7 — review of motion metrics.
- Granados A., Low-Beer N., Higham J., Kneebone R., Bello F. (2018) Real-time visualization and analysis of clinicians' performance during palpation in physical examinations. *IEEE Trans Biomed Eng* 65(9):2042–2051. doi:10.1109/TBME.2017.2780982 — same sensing paradigm (electromagnetic finger sensor + pressure pad) for digital rectal examination.

## Circular statistics (directions)

- Fisher N.I. (1993) *Statistical Analysis of Circular Data*. Cambridge University Press. doi:10.1017/CBO9780511564345 — mean direction, resultant length, axial data (doubled angles), rose diagrams. *Used for:* `heading_stats`.
- Berens P. (2009) CircStat: a MATLAB toolbox for circular statistics. *J Stat Softw* 31(10):1–21. doi:10.18637/jss.v031.i10 — the implementation reference for the same statistics.

## Sequence by area (scanpath methods from eye tracking)

- Ellis S.R., Stark L. (1986) Statistical dependency in visual scanning. *Hum Factors* 28(4):421–438. doi:10.1177/001872088602800405 — first-order Markov transition matrices between areas of interest.
- Krejtz K. et al. (2015) Gaze transition entropy. *ACM Trans Appl Percept* 13(1):4. doi:10.1145/2834121 — transition and stationary entropy of the AOI matrix. *Used for:* `transition_matrix`.
- Cristino F., Mathôt S., Theeuwes J., Gilchrist I.D. (2010) ScanMatch: a novel method for comparing fixation sequences. *Behav Res Methods* 42(3):692–700. doi:10.3758/BRM.42.3.692 — region strings and alignment. *Used for:* region string and sequence distance.
- Anderson N.C. et al. (2015) A comparison of scanpath comparison methods. *Behav Res Methods* 47(4):1377–1392. doi:10.3758/s13428-014-0550-3 — Levenshtein vs ScanMatch vs MultiMatch.
- Kübler T.C. et al. (2017) SubsMatch 2.0: scanpath comparison and classification based on subsequence frequencies. *Behav Res Methods* 49(3):1048–1064. doi:10.3758/s13428-016-0765-6 — n-gram representation (not implemented yet; the natural next step for the region strings).

## Trajectory similarity and clustering

- Sakoe H., Chiba S. (1978) Dynamic programming algorithm optimization for spoken word recognition. *IEEE Trans Acoust Speech Signal Process* 26(1):43–49. doi:10.1109/TASSP.1978.1163055 † — dynamic time warping. *Used for:* `ml.dtw`.
- Berndt D.J., Clifford J. (1994) Using dynamic time warping to find patterns in time series. *AAAI KDD Workshop* WS-94-03:359–370. — DTW for pattern discovery in series.
- Zheng Y. (2015) Trajectory data mining: an overview. *ACM Trans Intell Syst Technol* 6(3):29. doi:10.1145/2743025 — survey of segmentation, similarity and clustering.
- Endo Y., Toda H., Nishida K., Ikedo J. (2016) Classifying spatial trajectories using representation learning. *Int J Data Sci Anal* 2:107–117. doi:10.1007/s41060-016-0014-1 — trajectory rendered as an image, features learned by a deep network.
- Liang M. et al. (2021) An unsupervised learning method with convolutional auto-encoder for vessel trajectory similarity computation. *Ocean Eng* 225:108803. doi:10.1016/j.oceaneng.2021.108803 — trajectory → binary grid image → CAE → similarity (Ding's inspiration). *Used for:* images and shape distance.
- Li L., Li X., Yang Y., Dong J. (2019) Indoor tracking trajectory data similarity analysis with a deep convolutional autoencoder. *Sustain Cities Soc* 45:588–595. doi:10.1016/j.scs.2018.12.019 — 64×64 trajectory images with a CAE.
- Masci J., Meier U., Cireşan D., Schmidhuber J. (2011) Stacked convolutional auto-encoders for hierarchical feature extraction. *ICANN 2011*, LNCS 6791:52–59. doi:10.1007/978-3-642-21735-7_7 — the convolutional autoencoder. *Used for:* `ml.embed_cae`.
- Guo X., Liu X., Zhu E., Yin J. (2017) Deep clustering with convolutional autoencoders. *ICONIP 2017*, LNCS 10635:373–382. doi:10.1007/978-3-319-70096-0_39 — CAE + k-means lineage (DCEC).
- Xie J., Girshick R., Farhadi A. (2016) Unsupervised deep embedding for clustering analysis. *ICML 2016*, PMLR 48:478–487. — DEC (background).
- Turk M., Pentland A. (1991) Eigenfaces for recognition. *J Cogn Neurosci* 3(1):71–86. doi:10.1162/jocn.1991.3.1.71 — PCA of images (the fallback embedding and the shape distance).
- Rousseeuw P.J. (1987) Silhouettes: a graphical aid to the interpretation and validation of cluster analysis. *J Comput Appl Math* 20:53–65. doi:10.1016/0377-0427(87)90125-7 — choice of k.
- Sokal R.R., Michener C.D. (1958) A statistical method for evaluating systematic relationships. *Univ Kansas Sci Bull* 38:1409–1438. — average-linkage (UPGMA) clustering of a distance matrix.
- Torgerson W.S. (1952) Multidimensional scaling: I. Theory and method. *Psychometrika* 17:401–419. doi:10.1007/BF02288916 — the 2-D similarity map.

## Segmentation and smoothing

- Salvucci D.D., Goldberg J.H. (2000) Identifying fixations and saccades in eye-tracking protocols. *ETRA 2000*:71–78. doi:10.1145/355017.355028 † — velocity / dispersion thresholds for dwell vs transit (the logic behind sites and visits).
- Killick R., Fearnhead P., Eckley I.A. (2012) Optimal detection of changepoints with a linear computational cost. *J Am Stat Assoc* 107(500):1590–1598. doi:10.1080/01621459.2012.737745 — PELT (candidate for automatic episode boundaries; not implemented).
- Truong C., Oudre L., Vayatis N. (2020) Selective review of offline change point detection methods. *Signal Processing* 167:107299. doi:10.1016/j.sigpro.2019.107299 — the `ruptures` package.

## Previous work on this data set (Teams folder, `Project Documents/Previous Reports/`)

- Lu Q. (2022) The use of machine learning to analyse palpation patterns during clinical breast examination. MRes report, Imperial College London — sliding windows (1.4–1.8 s, 3/4 stride), time-plot images 28×28, convolutional autoencoder, no clustering.
- Ding R. (2023) Machine learning analysis of palpation patterns during clinical breast examination. MRes report, Imperial College London — ±300 mm range check, 4.2–5.4 s windows, three orthographic 64×64 binary views, three CAEs / Multi-VAE (Xu et al. 2021), k-means with k = 6 by elbow; clusters interpreted from video as left-hand micro-behaviours.
- Xu J. et al. (2021) Multi-VAE: learning disentangled view-common and view-peculiar visual representations for multi-view clustering. *ICCV 2021*:9214–9223. — the multi-view model Ding used (not reproduced here; a single CAE on the three stacked views is used instead).

## Colour

- Okabe M., Ito K. (2008) Color universal design: how to make figures and presentations that are friendly to colorblind people. https://jfly.uni-koeln.de/color/ — the categorical palette of regions, patterns and clusters.
