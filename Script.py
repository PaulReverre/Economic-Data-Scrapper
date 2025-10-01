"""
Live Economic Data Scraper - Pulls Real Data Daily
Automatically fetches today's actual economic events from live sources.
"""

import time
import schedule
import requests
from datetime import datetime, timedelta
from tabulate import tabulate
import colorama
from colorama import Fore, Style
from bs4 import BeautifulSoup
import json
import re


def get_impact_emoji(impact):
    """Return emoji based on impact level"""
    if isinstance(impact, str):
        impact_lower = impact.lower()
        if any(word in impact_lower for word in ['high', 'red', '3']):
            return '🔴'
        elif any(word in impact_lower for word in ['medium', 'yellow', '2']):
            return '🟡'
        elif any(word in impact_lower for word in ['low', 'green', '1']):
            return '🟢'
    return '⚪'


def clean_economic_value(value_str):
    """Clean and format economic values"""
    if not value_str or value_str in ['-', '', 'N/A', 'null', 'undefined']:
        return 'N/A'
    
    # Remove HTML tags and extra whitespace
    cleaned = re.sub(r'<[^>]+>', '', str(value_str)).strip()
    
    # Remove extra spaces and normalize
    cleaned = ' '.join(cleaned.split())
    
    return cleaned if cleaned else 'N/A'


def scrape_investing_com():
    """Scrape today's events from Investing.com"""
    print(f"{Fore.BLUE}📊 Fetching live data from Investing.com...{Style.RESET_ALL}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache'
    }
    
    try:
        # Get today's date in the format Investing.com expects
        today = datetime.now().strftime('%Y-%m-%d')
        url = f"https://www.investing.com/economic-calendar/"
        
        session = requests.Session()
        session.headers.update(headers)
        
        # Add some delay to avoid being blocked
        time.sleep(2)
        
        response = session.get(url, timeout=15)
        
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            events = []
            
            # Look for economic calendar table rows
            calendar_rows = soup.find_all('tr', class_=re.compile(r'js-event-item|calendar.*row|event.*row'))
            
            if not calendar_rows:
                # Try alternative selectors
                calendar_rows = soup.find_all('tr', attrs={'data-event-id': True})
            
            if not calendar_rows:
                # Fallback to any table rows that might contain economic data
                calendar_rows = soup.select('table tr')
            
            print(f"Found {len(calendar_rows)} potential event rows")
            
            for row in calendar_rows:
                try:
                    # Extract text content
                    row_text = row.get_text(' ', strip=True)
                    
                    # Skip if doesn't contain US or Canada indicators
                    if not any(indicator in row_text.upper() for indicator in ['USD', 'CAD', 'US ', 'CANADA', 'UNITED STATES']):
                        continue
                    
                    # Look for time pattern (HH:MM format)
                    time_match = re.search(r'\b(\d{1,2}:\d{2})\b', row_text)
                    if not time_match:
                        continue
                    
                    event_time = time_match.group(1)
                    
                    # Try to extract structured data from table cells
                    cells = row.find_all(['td', 'th'])
                    
                    if len(cells) >= 4:
                        # Typical structure: Time, Currency, Event, Actual, Forecast, Previous
                        event_name = ''
                        currency = ''
                        actual = 'N/A'
                        forecast = 'N/A'
                        previous = 'N/A'
                        
                        # Extract data from cells
                        for i, cell in enumerate(cells):
                            cell_text = cell.get_text(strip=True)
                            
                            # Look for currency indicators
                            if cell_text in ['USD', 'CAD']:
                                currency = cell_text
                            
                            # Look for event names (usually longer text)
                            elif len(cell_text) > 10 and not re.match(r'^[\d\.,\-%]+[KMB%]?$', cell_text):
                                if not event_name or len(cell_text) > len(event_name):
                                    event_name = cell_text
                            
                            # Look for numerical values (actual, forecast, previous)
                            elif re.match(r'^[\d\.,\-]+[KMB%]?$', cell_text) and cell_text not in ['N/A', '-']:
                                if actual == 'N/A':
                                    actual = cell_text
                                elif forecast == 'N/A':
                                    forecast = cell_text
                                elif previous == 'N/A':
                                    previous = cell_text
                        
                        # Determine country
                        country = 'US' if currency == 'USD' or 'US' in event_name.upper() else 'CA'
                        
                        # Determine impact level based on event type
                        impact = 'medium'  # default
                        high_impact_keywords = ['GDP', 'NFP', 'PAYROLL', 'UNEMPLOYMENT', 'CPI', 'INFLATION', 'INTEREST RATE', 'JOLTS', 'PCE']
                        low_impact_keywords = ['MORTGAGE', 'BUILDING PERMITS', 'HOUSING STARTS']
                        
                        event_upper = event_name.upper()
                        if any(keyword in event_upper for keyword in high_impact_keywords):
                            impact = 'high'
                        elif any(keyword in event_upper for keyword in low_impact_keywords):
                            impact = 'low'
                        
                        # Clean up event name
                        event_name = re.sub(r'\b(USD|CAD|US|CA)\b', '', event_name).strip()
                        event_name = ' '.join(event_name.split())  # Remove extra spaces
                        
                        if event_name and len(event_name) > 5:
                            event = {
                                'time': event_time,
                                'country': country,
                                'event': event_name[:50],  # Truncate long names
                                'actual': clean_economic_value(actual),
                                'forecast': clean_economic_value(forecast),
                                'previous': clean_economic_value(previous),
                                'impact': impact
                            }
                            events.append(event)
                            
                except Exception as e:
                    continue
            
            # Remove duplicates based on event name and time
            unique_events = []
            seen = set()
            for event in events:
                key = f"{event['time']}-{event['event'][:20]}"
                if key not in seen and event['event'] not in ['', 'N/A']:
                    unique_events.append(event)
                    seen.add(key)
                    
                    if len(unique_events) >= 20:  # Limit to prevent too many events
                        break
            
            if unique_events:
                print(f"{Fore.GREEN}✅ Successfully scraped {len(unique_events)} events from Investing.com{Style.RESET_ALL}")
                return unique_events
            
    except Exception as e:
        print(f"{Fore.YELLOW}⚠️  Investing.com error: {e}{Style.RESET_ALL}")
    
    return []


def scrape_yahoo_finance():
    """Scrape today's events from Yahoo Finance"""
    print(f"{Fore.BLUE}📊 Fetching live data from Yahoo Finance...{Style.RESET_ALL}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    try:
        url = "https://finance.yahoo.com/calendar/economic"
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code == 200:
            # Look for JSON data in the page
            json_pattern = r'root\.App\.main\s*=\s*(\{.*?\});'
            match = re.search(json_pattern, response.text)
            
            if match:
                try:
                    data = json.loads(match.group(1))
                    
                    # Navigate through the JSON structure to find economic events
                    events = []
                    if 'context' in data and 'dispatcher' in data['context']:
                        stores = data['context']['dispatcher']['stores']
                        
                        for store_key, store_data in stores.items():
                            if isinstance(store_data, dict) and 'events' in store_data:
                                for event_data in store_data['events']:
                                    if isinstance(event_data, dict):
                                        event = {
                                            'time': event_data.get('time', 'N/A'),
                                            'country': 'US',  # Yahoo Finance primarily US focused
                                            'event': event_data.get('name', 'Economic Event'),
                                            'actual': clean_economic_value(event_data.get('actual')),
                                            'forecast': clean_economic_value(event_data.get('forecast')),
                                            'previous': clean_economic_value(event_data.get('previous')),
                                            'impact': 'medium'
                                        }
                                        events.append(event)
                    
                    if events:
                        print(f"{Fore.GREEN}✅ Successfully scraped {len(events)} events from Yahoo Finance{Style.RESET_ALL}")
                        return events[:15]  # Limit events
                        
                except json.JSONDecodeError:
                    pass
        
    except Exception as e:
        print(f"{Fore.YELLOW}⚠️  Yahoo Finance error: {e}{Style.RESET_ALL}")
    
    return []


def scrape_marketwatch():
    """Scrape today's events from MarketWatch"""
    print(f"{Fore.BLUE}📊 Fetching live data from MarketWatch...{Style.RESET_ALL}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    try:
        url = "https://www.marketwatch.com/economy-politics/calendar"
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            events = []
            
            # Look for calendar events
            event_elements = soup.find_all(['tr', 'div'], class_=re.compile(r'calendar|event'))
            
            for element in event_elements:
                try:
                    text_content = element.get_text(' ', strip=True)
                    
                    # Look for time and economic indicators
                    time_match = re.search(r'\b(\d{1,2}:\d{2})\b', text_content)
                    if time_match and ('US' in text_content or 'Canada' in text_content):
                        
                        event = {
                            'time': time_match.group(1),
                            'country': 'US' if 'US' in text_content else 'CA',
                            'event': text_content[:50],
                            'actual': 'N/A',
                            'forecast': 'N/A',
                            'previous': 'N/A',
                            'impact': 'medium'
                        }
                        events.append(event)
                        
                except Exception:
                    continue
            
            if events:
                print(f"{Fore.GREEN}✅ Successfully scraped {len(events)} events from MarketWatch{Style.RESET_ALL}")
                return events[:10]
                
    except Exception as e:
        print(f"{Fore.YELLOW}⚠️  MarketWatch error: {e}{Style.RESET_ALL}")
    
    return []


def get_live_economic_data():
    """Get live economic data from multiple sources"""
    print(f"{Fore.CYAN}🔍 Fetching today's live economic events...{Style.RESET_ALL}")
    
    all_events = []
    
    # Try sources in order of reliability
    sources = [
        scrape_investing_com,
        scrape_yahoo_finance,
        scrape_marketwatch
    ]
    
    for source_func in sources:
        try:
            events = source_func()
            if events and len(events) > 0:
                all_events.extend(events)
                if len(all_events) >= 10:  # Stop if we have enough events
                    break
        except Exception as e:
            print(f"{Fore.RED}❌ {source_func.__name__} failed: {e}{Style.RESET_ALL}")
            continue
    
    # If no live data, provide today's date-specific fallback
    if not all_events:
        print(f"{Fore.YELLOW}⚠️  No live data available, using date-based fallback{Style.RESET_ALL}")
        current_date = datetime.now()
        
        # Simple fallback based on day of week
        fallback_events = [
            {
                'time': '08:30',
                'country': 'US',
                'event': f'Economic Data - {current_date.strftime("%A")}',
                'actual': 'N/A',
                'forecast': 'N/A',
                'previous': 'N/A',
                'impact': 'medium'
            }
        ]
        all_events = fallback_events
    
    # Remove duplicates and sort by time
    unique_events = []
    seen = set()
    
    for event in all_events:
        key = f"{event['time']}-{event['event'][:30]}"
        if key not in seen:
            unique_events.append(event)
            seen.add(key)
    
    # Sort by time
    unique_events.sort(key=lambda x: x['time'])
    
    return unique_events[:15]  # Return max 15 events


def display_events(events):
    """Display events in a clean table format"""
    if not events:
        print(f"{Fore.RED}❌ No events found for today{Style.RESET_ALL}")
        return
    
    colorama.init()
    
    today = datetime.now().strftime("%A, %B %d, %Y")
    current_time = datetime.now().strftime("%H:%M:%S")
    
    print(f"\n{Fore.CYAN}{'='*90}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}📊 LIVE ECONOMIC CALENDAR - {today.upper()}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}🇺🇸 United States & 🇨🇦 Canada Events{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{'='*90}{Style.RESET_ALL}\n")
    
    table_data = []
    for event in events:
        impact_emoji = get_impact_emoji(event.get('impact', 'medium'))
        country_flag = '🇺🇸' if event.get('country') == 'US' else '🇨🇦'
        
        # Status indicator
        actual_val = event.get('actual', 'N/A')
        if actual_val not in ['N/A', 'Scheduled', '']:
            status = " ✅"
        else:
            # Check if event time has passed
            try:
                current_hour = datetime.now().hour
                current_min = datetime.now().minute
                event_time = event.get('time', '00:00')
                event_hour, event_min = map(int, event_time.split(':'))
                
                if (current_hour > event_hour) or (current_hour == event_hour and current_min > event_min):
                    status = " ⏳"
                else:
                    status = " 📅"
            except:
                status = " 📅"
        
        row = [
            event.get('time', 'N/A'),
            f"{country_flag} {event.get('country', 'N/A')}",
            f"{impact_emoji} {event.get('event', 'N/A')[:40]}{status}",
            event.get('previous', 'N/A')[:12],
            event.get('forecast', 'N/A')[:12],
            actual_val[:12] if actual_val != 'N/A' else 'N/A'
        ]
        table_data.append(row)
    
    headers = [
        f"{Fore.YELLOW}TIME{Style.RESET_ALL}",
        f"{Fore.YELLOW}COUNTRY{Style.RESET_ALL}",
        f"{Fore.YELLOW}EVENT{Style.RESET_ALL}",
        f"{Fore.YELLOW}PREVIOUS{Style.RESET_ALL}",
        f"{Fore.YELLOW}FORECAST{Style.RESET_ALL}",
        f"{Fore.YELLOW}ACTUAL{Style.RESET_ALL}"
    ]
    
    print(tabulate(table_data, headers=headers, tablefmt="grid"))
    
    # Summary
    print(f"\n{Fore.GREEN}📈 LIVE DATA SUMMARY:{Style.RESET_ALL}")
    print(f"• Total Events: {len(events)}")
    
    us_events = len([e for e in events if e.get('country') == 'US'])
    ca_events = len([e for e in events if e.get('country') == 'CA'])
    released = len([e for e in events if e.get('actual', 'N/A') not in ['N/A', 'Scheduled', '']])
    
    print(f"• US Events: {us_events}")
    print(f"• Canada Events: {ca_events}")
    print(f"• Released: {released} ✅")
    print(f"• Pending: {len(events) - released} ⏳")
    
    impact_counts = {'high': 0, 'medium': 0, 'low': 0}
    for event in events:
        impact = event.get('impact', 'medium').lower()
        impact_counts[impact] = impact_counts.get(impact, 0) + 1
    
    for impact, count in impact_counts.items():
        if count > 0:
            emoji = get_impact_emoji(impact)
            print(f"• {impact.capitalize()} Impact: {count} {emoji}")
    
    print(f"\n{Fore.BLUE}🕒 Updated: {current_time}{Style.RESET_ALL}")
    print(f"{Fore.BLUE}📊 Source: Live Economic Data{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{'='*90}{Style.RESET_ALL}\n")


def run_live_calendar():
    """Run the live economic calendar"""
    print(f"{Fore.MAGENTA}🎯 Live Economic Calendar Scraper{Style.RESET_ALL}")
    print(f"{Fore.MAGENTA}📅 Pulls real data from live sources{Style.RESET_ALL}")
    print(f"{Fore.MAGENTA}🌎 Countries: United States & Canada{Style.RESET_ALL}")
    print(f"{Fore.MAGENTA}🔗 Sources: Investing.com, Yahoo Finance, MarketWatch{Style.RESET_ALL}")
    print(f"{Fore.MAGENTA}🔄 Run Date: {datetime.now().strftime('%A, %B %d, %Y at %H:%M')}{Style.RESET_ALL}\n")
    
    events = get_live_economic_data()
    display_events(events)


def main():
    """Main function"""
    colorama.init()
    
    # Run immediately
    run_live_calendar()
    
    # Schedule daily runs at 6 AM
    schedule.every().day.at("06:00").do(run_live_calendar)
    
    print(f"{Fore.GREEN}⏰ Live scraper active. Next run: {schedule.next_run()}{Style.RESET_ALL}")
    print(f"{Fore.GREEN}💡 Press Ctrl+C to stop the scheduler{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}💡 Script fetches fresh live data every time it runs{Style.RESET_ALL}\n")
    
    try:
        while True:
            schedule.run_pending()
            time.sleep(60)
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}👋 Live Economic Calendar stopped{Style.RESET_ALL}")


if __name__ == "__main__":
    # Check dependencies
    required_packages = ['requests', 'beautifulsoup4', 'tabulate', 'colorama', 'schedule']
    missing_packages = []
    
    for package in required_packages:
        try:
            if package == 'beautifulsoup4':
                __import__('bs4')
            else:
                __import__(package)
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        print(f"❌ Missing packages: {', '.join(missing_packages)}")
        print("📦 Install with: pip install requests beautifulsoup4 tabulate colorama schedule")
        exit(1)
    
    main()
