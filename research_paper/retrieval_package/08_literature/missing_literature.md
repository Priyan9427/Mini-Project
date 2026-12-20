# OceanX — Missing and Needed References

**Note:** DOIs marked "VERIFY DOI" must be independently confirmed before submission. No DOI is fabricated here.

---

## 1. GCOS climate data record requirements

**Gap:** The paper cites Huang2021 (OISST v2.1) for GCOS stability threshold discussion. Huang2021 is the OISST product paper; it does not define GCOS requirements. The authoritative GCOS source is needed.

**Recommended reference:**
- Global Climate Observing System (GCOS). *Systematic Observation Requirements for Satellite-Based Products for Climate (GCOS-154)*. World Meteorological Organization, 2011.
- Or the more recent: GCOS. *The 2016 Status of the Global Climate Observing System (GCOS-200)*. WMO, 2016.
- DOI: VERIFY DOI (WMO Technical Documents may not have DOIs; use official WMO URL)

---

## 2. LiuSingh1992 — entry type correction

The existing entry is typed @article but is a book chapter. The corrected BibTeX form is:

```bibtex
@incollection{LiuSingh1992,
  author    = {Liu, Regina Y. and Singh, Kesar},
  title     = {Moving Blocks Jackknife and Bootstrap Capture Weak Dependence},
  booktitle = {Exploring the Limits of Bootstrap},
  editor    = {LePage, Raoul and Billard, Lynne},
  publisher = {Wiley},
  year      = {1992},
  pages     = {225--248},
  note      = {% VERIFY DOI — no standard DOI for book chapters in this volume}
}
```

---

## 3. Andrews (1991) is already present

Andrews1991 is in references.bib (DOI: 10.2307/2938229). No action needed beyond DOI verification.

---

## 4. Original TOST / equivalence test reference

Wellek2010 is present. Consider also adding:
- Schuirmann, D.J. (1987). "A comparison of the two one-sided tests procedure and the power approach for assessing the equivalence of average bioavailability." *Journal of Pharmacokinetics and Biopharmaceutics*, 15(6):657–680. VERIFY DOI: 10.1007/BF01068419

This is the original TOST paper for bioequivalence; Wellek2010 is a textbook treatment. Including Schuirmann1987 strengthens the original-source citation.

---

## 5. OISST incorporation of ARGO — clarify citation

Riser2016 is cited for the statement that OISST uses ARGO in bias correction. However, Riser2016 is an ARGO program overview paper; the specific OISST-ARGO incorporation is better supported by:
- Huang2021 (already present) which explicitly describes ARGO use in DOISST v2.1
- Reynolds2007 (already present) for the original OI methodology

The Riser2016 citation for this specific claim should be supplemented or replaced with a direct statement from Huang2021.

---

## 6. Sieve bootstrap original reference

The paper cites Künsch1989 and Liu-Singh1992 for MBB. The sieve bootstrap (used in seasonal diagnostic calibration) has a separate origin:
- Bühlmann, P. (1997). "Sieve bootstrap for time series." *Bernoulli*, 3(2):123–148. VERIFY DOI: 10.2307/3318584
- Or: Kreiss, J.P. (1992). "Bootstrap procedures for AR(∞)-processes." In *Bootstrapping and Related Techniques*, Springer. VERIFY DOI.

If the paper describes the seasonal bootstrap as a "sieve bootstrap," at least one original reference should be cited.

---

## 7. Effective sample size for autocorrelated series

Given the paper's discussion of lag-1 autocorrelation 0.993 and HAC inference, a reference on effective sample size would strengthen the methodology section:
- Bayley, G.V. and Hammersley, J.M. (1946). "The effective number of independent observations in an autocorrelated time series." *Journal of the Royal Statistical Society (Supplement)*, 8(2):184–197. VERIFY DOI.
