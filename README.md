# Zambia job scraper

An hourly scraper that collects new job postings from GoZambiaJobs and lands them in Amazon S3 as timestamped CSV files, orchestrated by Apache Airflow.

![Airflow](https://img.shields.io/badge/Apache%20Airflow-2.x-2a78d6?style=flat-square&labelColor=3d444d) ![Licence](https://img.shields.io/badge/Licence-MIT-2a78d6?style=flat-square&labelColor=3d444d)

## Why

Zambian job boards publish new roles throughout the day, and the ones this project targets offer no API or feed you can filter. Checking them by hand means seeing the same listings again and missing the new ones. This scraper is the collection layer: it pulls only recent postings on a schedule and stores them where a database or dashboard, and later an alert, can pick them up.

## What I built

The scraper runs on an Ubuntu EC2 instance and Airflow triggers it remotely. Chrome runs on the EC2 host, not the Airflow worker, which keeps the browser and its system libraries off the scheduler.

1. **Trigger.** An Airflow DAG (`kazi_job_scraper`, `@hourly`) calls AWS Systems Manager `SendCommand` on the EC2 instance to run `run_scrapper.sh`, then polls the command status and fails the task if the script does not succeed.
2. **Availability check.** The scraper opens each configured job site in Chrome and keeps the ones that load without an error page.
3. **Scrape.** For gozambiajobs.com it clicks the "load more" button repeatedly, parses each batch with BeautifulSoup and stops as soon as it reaches a posting older than the look-back window (one day by default). The pinned post at the top of the list is skipped.
4. **Land.** Matching postings are written to a CSV with the columns `Title`, `Company`, `Location`, `Posted` and `Link`, uploaded to `s3://<bucket>/raw/gozambiajobs/gozambiajobs_<YYYYMMDD_HHMMSS>.csv`, and the local file is deleted.

Chrome runs under `xvfb-run`, a virtual display, so the scraper works on a server with no screen attached.

## How it works

```mermaid
flowchart LR
    A[Airflow DAG<br/>hourly] -->|SSM SendCommand| B[EC2 host]
    B --> C[run_scrapper.sh<br/>xvfb-run]
    C --> D[Selenium + Chrome]
    D --> E[gozambiajobs.com]
    D --> F[BeautifulSoup parse]
    F --> G[CSV]
    G --> H[(S3 raw/)]
```

## Run it

You need an AWS account, an S3 bucket, and an Ubuntu EC2 instance registered with Systems Manager (an instance role with `AmazonSSMManagedInstanceCore`, plus `s3:PutObject` on your bucket).

**On the EC2 instance**

```bash
# Chrome and its libraries (package names assume Ubuntu 24.04), plus Xvfb for xvfb-run
bash setup-chrome.sh
sudo apt install -y xvfb python3-venv

# Python environment and project files, in the paths run_scrapper.sh expects
python3 -m venv ~/kazi-env
~/kazi-env/bin/pip install -r requirements.txt
mkdir -p ~/kazi-project
cp scrapers/kazi-job-data.py ~/kazi-project/
cp scrapers/run_scrapper.sh ~/
cp .env.example ~/kazi-project/.env      # then set S3_BUCKET

# One manual run to check it works
bash ~/run_scrapper.sh && tail -n 20 ~/scraper.log
```

**On the Airflow host (Airflow 2.x)**

```bash
pip install apache-airflow boto3
cp dags/kazi_job_data_dag.py "$AIRFLOW_HOME/dags/"

# The worker needs AWS credentials allowed to call ssm:SendCommand and ssm:GetCommandInvocation
export SCRAPER_EC2_INSTANCE_ID=i-xxxxxxxxxxxxxxxxx
export AWS_REGION=us-east-1

airflow dags test kazi_job_scraper      # one-off run
airflow dags unpause kazi_job_scraper   # hourly from now on
```

All configuration is read from environment variables; `.env.example` lists them.

## Repository layout

```
dags/kazi_job_data_dag.py     Airflow DAG: triggers the scraper over SSM every hour
scrapers/kazi-job-data.py     Site check, Selenium scrape, CSV upload to S3
scrapers/run_scrapper.sh      EC2 entry point: activates the venv, runs under xvfb-run
setup-chrome.sh               Installs Google Chrome and its libraries on Ubuntu
```

## Limitations and next steps

- The DAG polls SSM for about 50 seconds (10 checks, 5 seconds apart), but a scrape waits 20 seconds for the first page and 15 seconds after every "load more" click. A long run can be marked failed while it is still going, and the retry can then start a second copy. Polling until a terminal status, with an overall timeout, would fix this.
- With an hourly schedule and a one-day look-back, consecutive files overlap. Deduplication has to happen downstream, for example a unique key on the posting link.
- Only gozambiajobs.com is scraped. jobsearchzm.com is checked for availability but has no parser yet, and the "load more" button is located by a page-specific XPath that will break if the site layout changes.
- Next: load the raw files into PostgreSQL with deduplication, send Slack alerts for new postings that match saved keywords, and build a Looker Studio dashboard on top of the table.

## Data & credits

Job postings are collected from [gozambiajobs.com](https://gozambiajobs.com/). The listings belong to the site and the employers who posted them; this project stores titles, companies, locations, dates and links only. Check a site's terms before running a scraper against it.

## Licence

MIT. See `LICENSE`.
