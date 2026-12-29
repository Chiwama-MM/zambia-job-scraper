# Import necessary libraries
# This is a job data web scraping script that collects job data and sends to S3
from bs4 import BeautifulSoup
import pandas as pd
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
import time
import os
import boto3

try:
    from dotenv import load_dotenv  # python-dotenv is in requirements.txt
    load_dotenv()
except ImportError:
    pass

# Define URLs and test if website is available

def job_websites():

    # Define Chrome options
    chrome_options = Options()
    chrome_options.add_argument("--log-level=3")  # Set log level to ERROR to reduce console output
   
   # Set up the Selenium WebDriver (using Chrome here)
    service = Service()
    driver = webdriver.Chrome(service=service, options=chrome_options)

    # Empty list to store available job websites
    available_websites = []

    # List of job websites to check
    urls = [
        "https://gozambiajobs.com/",
        "https://jobsearchzm.com/"
    ]
    # Check if each website is available
    for site in urls:
        try:
            driver.get(site)
            time.sleep(2)  # wait for page to load
            if "Error" not in driver.title:
                print(f"{site} is available.")
                available_websites.append(site)
            else:
                print(f"{site} might be having issues.")
        except Exception as e:
            print(f"Failed to load {site}: {e}")

    driver.quit()
    return available_websites

# Function to scrape from gozambiajobs.com
def scrape_gozambiajobs(available_websites):
    url = next((u for u in available_websites if "gozambiajobs.com" in u), None)
    if not url:
        print("GozambiaJobs is not in the list. Skipping.")
        return []

    # Set number of days to look back for job postings
    days_to_look_back = 1  # Change this value to adjust the scraping window

    # Define the cutoff date
    cutoff_date = datetime.today().date() - timedelta(days=days_to_look_back)
    all_job_listings = []

    # Set Chrome options
    chrome_options = Options()
    chrome_options.add_argument("--log-level=3")  # Suppress console output

    # Initialize WebDriver
    service = Service()
    driver = webdriver.Chrome(service=service, options=chrome_options)

    try:
        driver.get(url)
        time.sleep(20)  # Allow page to fully render

        stop_loading = False

        while True:
            try:
                load_more_button = driver.find_element(By.XPATH, '//*[@id="post-25"]/div/div/div/a/strong')
                driver.execute_script("arguments[0].click();", load_more_button)
                print("Button clicked successfully using JavaScript.")
                time.sleep(15)
            except Exception as e:
                print(f"Failed to click the button or no more listings to load: {e}")
                break

            html_data = driver.page_source
            soup = BeautifulSoup(html_data, 'html.parser')
            listings_container = soup.find('ul', class_='job_listings')

            if listings_container:
                listings = listings_container.find_all('li', class_='job_listing')

                if listings:
                    print(f'Found {len(listings)} job listings')
                    page_has_valid_job = False

                    for index, listing in enumerate(listings[1:], start=2):  # Skip pinned post
                        job_title = listing.find('h3').get_text(strip=True) if listing.find('h3') else 'N/A'
                        company_name = listing.find('div', class_='company').get_text(strip=True) if listing.find('div', class_='company') else 'N/A'
                        location = listing.find('div', class_='location').get_text(strip=True) if listing.find('div', class_='location') else 'N/A'

                        time_tag = listing.find('time')
                        if time_tag and time_tag.has_attr('datetime'):
                            post_date_str = time_tag['datetime']
                            post_date = datetime.strptime(post_date_str, "%Y-%m-%d")
                        else:
                            continue

                        job_link = listing.find('a', href=True)['href'] if listing.find('a', href=True) else 'N/A'

                        if post_date.date() >= cutoff_date:
                            job_info = {
                                "Title": job_title,
                                "Company": company_name,
                                "Location": location,
                                "Posted": post_date_str,
                                "Link": job_link
                            }
                            all_job_listings.append(job_info)
                            page_has_valid_job = True
                        else:
                            print(f"Job '{job_title}' posted on {post_date_str} is older than the cutoff date. Stopping further clicks.")
                            stop_loading = True
                            break

                    if stop_loading:
                        print("Stopping further clicks due to reaching a job older than the cutoff date.")
                        break

                    if not page_has_valid_job:
                        print("No new jobs found on this page. Ending pagination.")
                        break

        if all_job_listings:
            print(f"\nCollected {len(all_job_listings)} job listings within the last {days_to_look_back} days:")
        else:
            print("No job listings were collected within the specified date range.")

    except StopIteration:
        print("Reached job postings older than the cutoff date. Stopping further clicks.")
    finally:
        driver.quit()
        return all_job_listings or []

# Upload the CSV file to an S3 bucket
def save_to_csv_and_upload(job_listings, bucket_name=None, s3_folder=None):
    bucket_name = bucket_name or os.environ["S3_BUCKET"]
    s3_folder = s3_folder or os.environ.get("S3_PREFIX", "raw")
    if job_listings and len(job_listings) > 0:
        # Create a timestamped filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"gozambiajobs_{timestamp}.csv"
        
        # Save to local file
        df = pd.DataFrame(job_listings)
        df.to_csv(filename, index=False)
        print(f"✅ Job listings saved locally to {filename}")
        
        # Upload to S3
        s3_key = f"{s3_folder}/gozambiajobs/{filename}"
        s3 = boto3.client('s3')
        
        try:
            s3.upload_file(Filename=filename, Bucket=bucket_name, Key=s3_key)
            print(f"✅ Uploaded to S3: s3://{bucket_name}/{s3_key}")
        except Exception as e:
            print(f"Upload failed: {e}")
        
        # Optional: Clean up local file
        os.remove(filename)
    else:
        print("No job listings to save or upload.")

# Main function to run the scraper
def main():
    print("Checking available job websites...")
    available_websites = job_websites()
    
    if not available_websites:
        print("No job websites are available. Exiting.")
        return
    
    print("Available job websites:", available_websites)
    
    print("Scraping gozambiajobs.com...")
    gozambiajobs_data = scrape_gozambiajobs(available_websites)
    
    if gozambiajobs_data:
        save_to_csv_and_upload(gozambiajobs_data)
    else:
        print("No job data collected from gozambiajobs.com.")

# Run the main function

if __name__ == "__main__":
    main()