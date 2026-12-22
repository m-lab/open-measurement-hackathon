# Replicating a SIGCOMM paper with IYP

## Team

- Sebastian Kappes, Max Planck Institute for Informatics
- Sina Rostami, Max Planck Institute for Informatics

## TL;DR

Using the Internet Yellow Pages (IYP), we managed to reproduce key findings of a
2025 SIGCOMM paper that looks into the dependence of web
infrastructure across countries.

## Problem

The paper “Formalizing Dependence of Web Infrastructure” (SIGCOMM 2025) by Habib et al. ([paper](https://dl.acm.org/doi/10.1145/3718958.3750492)) analyzes how centralized the infrastructure used to host popular web pages (i.e., the hosting providers, the DNS providers, and the Certificate Authorities) is in different countries. For this, the authors did active measurements on the top 10K websites from the Chrome user experience report ([CrUX](https://developer.chrome.com/docs/crux)).

Since [Internet Yellow Pages (IYP)](https://iyp.iijlab.net/) contain almost all of the required data, for our IMC 2027 hackathon project, we therefore wanted to find out: can we quickly reproduce key findings from the paper using only the IYP?

## What we did + Outcome

Let's look at Figure 7 from the paper, which shows the share of hosting providers in countries.

![figure_7_paper](./figures/figure_7_paper.png)

The query we wrote to reproduce this finding can be found in the [code](./code/main.ipynb).
We decided to confine ourselves to a subset of 7 countries for now. Here is our
resulting scaled-down version of Figure 7:

![figure_7_reproduced](./figures/figure_7_reproduced.png)

As you can see, Cloudflare clearly dominates in most countries.
The original paper found that there is one notable exception to this, Japan.
Indeed, if you compare the percentages of websites hosted by Cloudflare in our Figure to the original one, they roughly match up, and we also clearly see a much lower share of sites hosted on Cloudflare in Japan!

Similarly, we also reproduced figures showing the share of different DNS providers ([Figure 14](./figures/figure_14_reproduced.png)) and TLDs ([Figure 16](./figures/figure_16_reproduced.png)). Both of them were remarkably similar to their counterparts.

One figure that was not so easily to reproduce was the one showing the popular certificate authorities across different countries ([Figure 15](./figures/figure_15_reproduced.png)). The Yellow Pages do not include data on certificates (yet), so we decided to improvise and took CT log data from Cloudflare Radar that we matched to countries based on ccTLDs (this method is slightly different form the original paper, so the number slightly diverge).

In the end, our hackathon project was a fun way for us to test how much you can get out of the Yellow pages as a researcher. We were delighted to find that we could, in a few hours, get scaled down versions of figures that usually would take weeks of setup and data collection. The best part of this is that we could show that the finding of the original paper are reproducible. And now that we have queries to do this analysis, we can easily come back in the future to see how things might change.

## Dataset and Tools used

- [Internet Yellow Pages](https://iyp.iijlab.net/)
- [Cloudflare Radar](https://radar.cloudflare.com/)
- Python 3.15 and matplotlib used for plotting.

## Project Idea

Based on the IIJ idea "Reproducing a paper with IYP".

## Status and Next Steps

We were able to reproduce the key findings of the paper. Next steps may involve extending
the set of countries and longitudinal analysis.

## Links

- Code: [scripts](./code/)
- Paper: [Formalizing Dependence of Web Infrastructure](https://dl.acm.org/doi/10.1145/3718958.3750492)
