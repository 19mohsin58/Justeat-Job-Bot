import time
import json
import urllib.request
import urllib.parse
import shutil
import os
from datetime import datetime
from playwright.sync_api import sync_playwright
from playwright_stealth import Stealth

# Helper to load configuration
def load_config():
    try:
        with open("config.json", "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"[-] Error loading config.json: {e}")
        return None

# Telegram message sender using built-in urllib
def send_telegram_message(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": text}).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=payload,
        headers={'Content-Type': 'application/json'},
        method='POST'
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = response.status
            print(f"[Telegram] Message sent. Status: {status}")
            return status == 200
    except Exception as e:
        print(f"[Telegram] Failed to send message: {e}")
        return False

# CallMeBot WhatsApp Message/Call sender using built-in urllib
def send_callmebot(phone, apikey, text, make_call=False):
    encoded_text = urllib.parse.quote(text)
    if not make_call:
        # Send WhatsApp Message
        url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={encoded_text}&apikey={apikey}"
    else:
        # Trigger WhatsApp/Telegram Call
        url = f"https://api.callmebot.com/start.php?user={phone}&text={encoded_text}&lang=en"
    
    req = urllib.request.Request(url, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = response.status
            print(f"[CallMeBot] Notification sent (call={make_call}). Status: {status}")
            return status == 200
    except Exception as e:
        print(f"[CallMeBot] Failed to send notification (call={make_call}): {e}")
        return False

# Helper to send notifications using all enabled channels
def send_notification(text, config):
    try:
        # Telegram
        tel_cfg = config.get("notifications", {}).get("telegram", {})
        if tel_cfg and tel_cfg.get("enabled"):
            send_telegram_message(tel_cfg.get("bot_token"), tel_cfg.get("chat_id"), text)
        
        # WhatsApp
        wa_cfg = config.get("notifications", {}).get("whatsapp_callmebot", {})
        if wa_cfg and wa_cfg.get("enabled"):
            send_callmebot(wa_cfg.get("phone"), wa_cfg.get("apikey"), text, make_call=False)
            if wa_cfg.get("call_enabled"):
                call_text = text[:100]
                send_callmebot(wa_cfg.get("call_phone", wa_cfg.get("phone")), wa_cfg.get("apikey"), call_text, make_call=True)
    except Exception as e:
        print(f"[-] Error in send_notification: {e}")

# Helper to handle and remove cookie banners to prevent pointer interception
def handle_cookie_banner(page):
    try:
        # Try to click the Accept/Accetta button
        accept_btn = page.locator("pie-cookie-banner button:has-text('Accept'), pie-cookie-banner button:has-text('Accetta'), pie-cookie-banner button:has-text('OK')").first
        if accept_btn.is_visible():
            accept_btn.click(timeout=1500)
            page.wait_for_timeout(500)
    except:
        pass
        
    try:
        # Delete elements from DOM completely to prevent interception of mouse clicks
        page.evaluate("""
            const banners = document.querySelectorAll('pie-cookie-banner, #pie_cookie_bar, .cookie_bar, [class*="cookie"]');
            banners.forEach(el => el.remove());
        """)
    except:
        pass

# Helper to find and click a visible button by its text content
def click_button_by_text(page, text):
    for selector in [f"button:has-text('{text}')", f"[role='button']:has-text('{text}')", f"div:has-text('{text}')"]:
        loc = page.locator(selector)
        for idx in range(loc.count()):
            candidate = loc.nth(idx)
            try:
                if candidate.is_visible() and candidate.is_enabled():
                    inner = candidate.inner_text().strip()
                    if len(inner) <= 15:
                        candidate.click(timeout=1000)
                        return True
            except:
                pass
    return False

# Helper to click proceed and wait dynamically for the step to transition
def click_proceed_and_wait(page, step):
    try:
        proceed_btn = page.locator("button:has-text('Proceed'), button:has-text('Avanti'), button:has-text('Next')").first
        if proceed_btn.is_visible() and proceed_btn.is_enabled():
            proceed_btn.click()
            print(f"    [proceed] Clicked Proceed button.")
        else:
            proceed_btn.click(force=True)
            print(f"    [proceed] Force clicked Proceed button.")
            
        # Wait up to 5 seconds dynamically for the current step to change
        start_time = time.time()
        while time.time() - start_time < 5:
            page.wait_for_timeout(500)
            if get_current_step(page) != step:
                print(f"    [proceed] Step transitioned from {step} to {get_current_step(page)}.")
                return True
    except Exception as e:
        print(f"    [proceed] Error during Proceed click: {e}")
    return False

# State detection logic based on visible page content
def get_current_step(page):
    if page.locator("text=Select the city").first.is_visible() or page.locator("text=Select the city in which you want to work").first.is_visible():
        return "step_1"
    
    if page.locator("text=Before you become a courier").first.is_visible():
        return "step_2"
    
    if page.locator("text=Tell us about yourself").first.is_visible():
        return "step_3"
    
    if page.locator("text=Have a referral code").first.is_visible():
        return "step_3_referral"
        
    if page.locator("text=Are you 18 years old or above").first.is_visible():
        return "step_4_age"
    
    if page.locator("text=Based on the availability below").first.is_visible() or page.locator("text=shifts would you prefer").first.is_visible():
        return "step_4_shifts"
        
    if page.locator("text=Choose the vehicle you would like to use").first.is_visible():
        return "step_4_vehicle_selection"
        
    # Check if Finish application is a heading in the main body (not in the header stepper)
    step_5_heading = page.locator("h1:has-text('Finish application'), h2:has-text('Finish application'), h1:has-text('Finish your application'), h2:has-text('Finish your application')").first
    if step_5_heading.is_visible():
        return "step_5"

    return "unknown"

# Navigation helper to go back to Step 4 from Step 5
def go_to_vehicle_step(page):
    current = get_current_step(page)
    if current in ["step_4_vehicle_selection", "step_4_shifts", "step_4_age"]:
        return True
        
    print("[*] Navigating back to Step 4...")
    
    # Attempt 1: Click the Step 4 header tab
    step_4_headers = page.locator("text='Step 4' i")
    for idx in range(step_4_headers.count()):
        header = step_4_headers.nth(idx)
        try:
            if header.is_visible():
                header.click(timeout=2000)
                page.wait_for_timeout(1500)
                new_step = get_current_step(page)
                if new_step in ["step_4_vehicle_selection", "step_4_shifts", "step_4_age"]:
                    return True
        except:
            pass
            
    # Attempt 2: Click 'Back' button repeatedly (up to 3 times) to get out of Step 5
    for _ in range(3):
        if get_current_step(page) == "step_5":
            back_btn = page.locator("button:has-text('Back'), button:has-text('Indietro')").first
            if back_btn.is_visible():
                try:
                    back_btn.click()
                    page.wait_for_timeout(1500)
                except:
                    break
            else:
                break
                
    return get_current_step(page) in ["step_4_vehicle_selection", "step_4_shifts", "step_4_age"]

# Helper to completely reset client-side session storage and cookies
def reset_form_state(page):
    try:
        page.context.clear_cookies()
        page.evaluate("() => { try { localStorage.clear(); sessionStorage.clear(); } catch(e){} }")
        print("[*] Browser cookies and local/session storage cleared.")
    except Exception as e:
        print(f"[-] Error clearing session state: {e}")

# Processes the entire wizard sequence for a single city
def process_flow_for_city(page, city, config):
    print(f"\n[~] Checking availability for: {city.upper()}...")
    
    # If the page is already on Step 5, go back to vehicle selection to check options
    if get_current_step(page) == "step_5":
        go_to_vehicle_step(page)
        
    for action in range(25):
        handle_cookie_banner(page)
        step = get_current_step(page)
        print(f"    - Current step: {step.upper()}")
        
        # Helper: Get the Proceed button on the page
        proceed_btn = page.locator("button:has-text('Proceed'), button:has-text('Avanti')").first
        
        if step == "step_1":
            # Select City
            select_dropdown = page.locator("select").first
            if select_dropdown.is_visible():
                try:
                    select_dropdown.select_option(label=city)
                except:
                    try:
                        select_dropdown.select_option(value=city)
                    except:
                        pass
            else:
                combobox = page.locator("input[role='combobox'], [aria-haspopup='listbox'], div[class*='select']").first
                if combobox.is_visible():
                    combobox.click()
                    page.wait_for_timeout(1000)
                    option = page.locator(f"role=option[name='{city}' i], text='{city}'").first
                    if option.is_visible():
                        option.click()
                    else:
                        combobox.fill(city)
                        page.keyboard.press("Enter")
            
            page.wait_for_timeout(1000)
            click_proceed_and_wait(page, step)
            
        elif step == "step_2":
            # Ensure requirements cards are checked / clicked if any are empty
            # Simply proceed as they are usually checked in persistent sessions, or click cards
            requirement_cards = page.locator("div[class*='card'], div[role='checkbox']")
            for idx in range(requirement_cards.count()):
                try:
                    requirement_cards.nth(idx).click(timeout=500)
                except:
                    pass
            
            click_proceed_and_wait(page, step)
            
        elif step == "step_3":
            # Personal details input filling
            info = config["personal_info"]
            
            first_name_input = page.locator("input[name='firstName'], input[id*='firstName'], input[placeholder*='First name']").first
            if first_name_input.is_visible():
                print("    [step_3] First name input is visible.")
                if not first_name_input.input_value():
                    first_name_input.click()
                    first_name_input.press_sequentially(info["first_name"], delay=50)
                    print(f"    [step_3] Filled first name: {info['first_name']}")
            else:
                print("    [step_3] First name input NOT visible!")
                
            last_name_input = page.locator("input[name='lastName'], input[id*='lastName'], input[placeholder*='Last name']").first
            if last_name_input.is_visible():
                print("    [step_3] Last name input is visible.")
                if not last_name_input.input_value():
                    last_name_input.click()
                    last_name_input.press_sequentially(info["last_name"], delay=50)
                    print(f"    [step_3] Filled last name: {info['last_name']}")
            else:
                print("    [step_3] Last name input NOT visible!")
                
            email_input = page.locator("input[type='email'], input[name='email']").first
            if email_input.is_visible():
                print("    [step_3] Email input is visible.")
                if not email_input.input_value():
                    email_input.click()
                    email_input.press_sequentially(info["email"], delay=50)
                    print(f"    [step_3] Filled email: {info['email']}")
            else:
                print("    [step_3] Email input NOT visible!")
                
            phone_input = page.locator("input[type='tel'], input[name='phone']").first
            if phone_input.is_visible():
                print("    [step_3] Phone input is visible.")
                
                # Ensure Italy (+39) is selected in the phone country code dropdown
                try:
                    # Check if there is a select element for country code
                    country_select = page.locator("select[name*='countryCode'], select[class*='country'], select[id*='country']").first
                    if country_select.count() > 0 and country_select.is_visible():
                        country_select.select_option(label="Italy")
                        print("    [step_3] Selected Italy in standard select element.")
                    else:
                        prefix_el = phone_input.locator("..").locator("button").first
                        if prefix_el.is_visible():
                            current_prefix = prefix_el.inner_text().strip()
                            print(f"    [step_3] Current phone prefix shown: '{current_prefix}'")
                            if "+39" not in current_prefix:
                                prefix_el.click()
                                page.wait_for_timeout(500)
                                italy_opt = page.locator("li:has-text('Italy'), li:has-text('Italia'), li:has-text('+39'), [role='option']:has-text('+39')").first
                                if italy_opt.is_visible():
                                    italy_opt.click()
                                    print("    [step_3] Selected Italy (+39) in dropdown list.")
                                else:
                                    # Fallback to key typing
                                    prefix_el.focus()
                                    page.keyboard.type("Italy")
                                    page.keyboard.press("Enter")
                                    print("    [step_3] Focused prefix and typed 'Italy' fallback.")
                                page.wait_for_timeout(500)
                except Exception as e:
                    print(f"    [step_3] Error selecting country code: {e}")

                if not phone_input.input_value():
                    phone_input.click()
                    phone_input.press_sequentially(info["phone_number"], delay=50)
                    print(f"    [step_3] Filled phone: {info['phone_number']}")
            else:
                print("    [step_3] Phone input NOT visible!")
            
            # Scroll down to make all inputs and consent options visible
            try:
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(800)
            except:
                pass

            # Toggle WhatsApp consent checkbox
            whatsapp_chk = page.locator("input[type='checkbox']").first
            try:
                if whatsapp_chk.count() > 0:
                    is_checked = whatsapp_chk.is_checked()
                    print(f"    [step_3] WhatsApp checkbox checked: {is_checked}")
                    if not is_checked:
                        whatsapp_label = page.locator("text=contact me over Whatsapp, text=Whatsapp").first
                        if whatsapp_label.is_visible():
                            whatsapp_label.click(force=True)
                            print("    [step_3] Clicked WhatsApp label.")
                        else:
                            whatsapp_chk.click(force=True)
                            print("    [step_3] Force clicked WhatsApp input directly.")
                else:
                    print("    [step_3] WhatsApp checkbox input NOT found!")
            except Exception as e:
                print(f"    [step_3] Error checking/clicking WhatsApp consent: {e}")
                        
            # Toggle Data retention consent checkbox
            data_chk = page.locator("input[type='checkbox']").last
            try:
                if data_chk.count() > 0:
                    is_checked = data_chk.is_checked()
                    print(f"    [step_3] Data consent checkbox checked: {is_checked}")
                    if not is_checked:
                        data_label = page.locator("text=data will be used, text=12 months").first
                        if data_label.is_visible():
                            data_label.click(force=True)
                            print("    [step_3] Clicked Data consent label.")
                        else:
                            data_chk.click(force=True)
                            print("    [step_3] Force clicked Data consent input directly.")
                else:
                    print("    [step_3] Data consent checkbox input NOT found!")
            except Exception as e:
                print(f"    [step_3] Error checking/clicking Data consent: {e}")
            
            # Select "Yes" for the WhatsApp linked question inside its question container
            clicked_yes = False
            try:
                whatsapp_question = page.locator("fieldset:has-text('linked to your WhatsApp'), div:has-text('linked to your WhatsApp')").first
                if whatsapp_question.is_visible():
                    yes_btn = whatsapp_question.locator("text=Yes").first
                    if yes_btn.is_visible():
                        yes_btn.click(force=True)
                        clicked_yes = True
                        print("    [step_3] Clicked WhatsApp 'Yes' button inside container.")
                
                if not clicked_yes:
                    # Fallback to general click
                    clicked_yes = click_button_by_text(page, "Yes")
                    print(f"    [step_3] Clicked WhatsApp 'Yes' button (general fallback): {clicked_yes}")
            except Exception as e:
                print(f"    [step_3] Error clicking WhatsApp 'Yes' button: {e}")
            
            # Print any visible validation/error messages on the page
            try:
                errors = page.locator("[class*='error'], [class*='invalid'], [id*='error'], [class*='warning']")
                for idx in range(errors.count()):
                    err = errors.nth(idx)
                    if err.is_visible() and err.inner_text().strip():
                        print(f"    [step_3] Visible form error/warning: '{err.inner_text().strip()}'")
            except:
                pass
                
            page.wait_for_timeout(1000)
            click_proceed_and_wait(page, step)
            
        elif step == "step_3_referral":
            # Select "No" for referral code inside its container
            clicked_no = False
            try:
                referral_question = page.locator("fieldset:has-text('referral code'), div:has-text('referral code')").first
                if referral_question.is_visible():
                    no_btn = referral_question.locator("text=No").first
                    if no_btn.is_visible():
                        no_btn.click(force=True)
                        clicked_no = True
                        print("    [step_3_referral] Clicked Referral 'No' button inside container.")
                
                if not clicked_no:
                    clicked_no = click_button_by_text(page, "No")
                    print(f"    [step_3_referral] Clicked Referral 'No' button (general fallback): {clicked_no}")
            except Exception as e:
                print(f"    [step_3_referral] Error clicking Referral 'No' button: {e}")
            
            page.wait_for_timeout(1000)
            click_proceed_and_wait(page, step)
            
        elif step == "step_4_age":
            # Select "Yes" for age 18+ check inside its container
            clicked_yes = False
            try:
                age_question = page.locator("fieldset:has-text('18 years old or above'), div:has-text('18 years old or above')").first
                if age_question.is_visible():
                    yes_btn = age_question.locator("text=Yes").first
                    if yes_btn.is_visible():
                        yes_btn.click(force=True)
                        clicked_yes = True
                        print("    [step_4_age] Clicked Age 'Yes' button inside container.")
                
                if not clicked_yes:
                    clicked_yes = click_button_by_text(page, "Yes")
                    print(f"    [step_4_age] Clicked Age 'Yes' button (general fallback): {clicked_yes}")
            except Exception as e:
                print(f"    [step_4_age] Error clicking Age 'Yes' button: {e}")
            
            page.wait_for_timeout(1000)
            click_proceed_and_wait(page, step)
            
        elif step == "step_4_shifts":
            # Print body text to diagnose page content
            try:
                print("    [step_4_shifts] Debug visible page text (first 500 chars):")
                print("    " + page.locator("body").inner_text()[:500].replace("\n", " \n    "))
            except Exception as debug_err:
                print(f"    [step_4_shifts] Error printing page text: {debug_err}")

            # Check if there is a 'Load more options' link/button to expand the list
            try:
                load_more = page.locator("text=Load more").first
                if not load_more.is_visible():
                    load_more = page.locator("text=Mostra altre").first
                if not load_more.is_visible():
                    load_more = page.locator("text=Carica altre").first
                    
                if load_more.is_visible():
                    print("    [step_4_shifts] Clicking 'Load more' to expand list...")
                    load_more.click(force=True)
                    page.wait_for_timeout(1000)
            except Exception as e:
                print(f"    [step_4_shifts] Note: 'Load more options' click skipped: {e}")

            # Try to select the 'Full availability' option first
            shifts_full = page.locator("text=Full availability").first
            clicked = False
            try:
                if shifts_full.is_visible():
                    shifts_full.click(force=True)
                    clicked = True
                    print("    [step_4_shifts] Clicked 'Full availability' option.")
                else:
                    # Try fallbacks for full availability
                    for fallback_text in ["all days of the week", "Disponibilità totale", "Tutti i giorni"]:
                        fb_el = page.locator(f"text={fallback_text}").first
                        if fb_el.is_visible():
                            fb_el.click(force=True)
                            clicked = True
                            print(f"    [step_4_shifts] Clicked fallback shift option: '{fallback_text}'")
                            break
            except Exception as e:
                print(f"    [step_4_shifts] Error trying to select full availability: {e}")

            # If Full Availability is not found or visible, click the first available shift option card
            if not clicked:
                print("    [step_4_shifts] Full availability not found. Selecting the best available shift option...")
                try:
                    # Find any visible text element containing common shift words
                    for text_pattern in ["from", "till", "Dinner", "lunch", "weekday"]:
                        loc = page.locator(f"text={text_pattern}")
                        for c_idx in range(loc.count()):
                            choice = loc.nth(c_idx)
                            if choice.is_visible():
                                txt = choice.inner_text().strip()
                                txt_lower = txt.lower()
                                # Avoid clicking Proceed, Back, or page headers
                                if txt and len(txt) < 80 and not any(x in txt_lower for x in ["proceed", "back", "avanti", "indietro", "availability below"]):
                                    choice.click(force=True)
                                    clicked = True
                                    print(f"    [step_4_shifts] Selected best available shift: '{txt.replace('\n', ' ')}'")
                                    break
                        if clicked:
                            break
                except Exception as select_err:
                    print(f"    [step_4_shifts] Error selecting first available shift: {select_err}")

            page.wait_for_timeout(1000)
            click_proceed_and_wait(page, step)
            
        elif step == "step_4_vehicle_selection":
            print("    [step_4_vehicle_selection] Waiting 2 seconds for vehicle options to load...")
            page.wait_for_timeout(2000)
            
            # Look for E-Bike / Electric bike options
            ebike_keywords = [
                "e-bike", "ebike", "electric", "e-bici", "e-bicycle", "e-cycle", 
                "e-scooter", "e-motor", "e-vehicle", "e-moped", "e-car",
                "bicicletta elettrica", "bici elettrica", "ciclomotore elettrico"
            ]
            bicycle_keywords = ["bicycle", "bicicletta", "bici", "cycle"]
            
            # Locate all potential option cards, buttons, list items, labels, or divs
            candidates = page.locator("label, button, [role='button'], [role='radio'], [role='option'], div[class*='option'], div[class*='card'], div[class*='vehicle'], li")
            
            # Print all available vehicle options for diagnostic logging
            print("    [step_4_vehicle_selection] Listing all visible option choices:")
            visible_choices = []
            options_data = [] # List of tuples: (locator, text)
            
            for idx in range(candidates.count()):
                candidate = candidates.nth(idx)
                try:
                    if candidate.is_visible():
                        txt = candidate.inner_text().strip().replace("\n", " ")
                        if txt and len(txt) < 80:
                            # Avoid duplicates in diagnostic printing
                            if txt not in visible_choices:
                                visible_choices.append(txt)
                                print(f"      - '{txt}'")
                            options_data.append((candidate, txt))
                except:
                    pass
            
            # Filter actual vehicle options (ignore cookie notices, language flags like 'IT', layout headers, etc.)
            valid_options = []
            for candidate, text in options_data:
                text_lower = text.lower()
                if len(text) < 4:  # Ignore short language tags like 'IT' or codes
                    continue
                if any(skip in text_lower for skip in [
                    "please note", "searching for it", "choose the vehicle", 
                    "we have a few", "proceed", "back", "avanti", "indietro",
                    "select", "cookie", "privacy", "policy", "english", "italiano", "terms"
                ]):
                    continue
                # Prevent duplicates of the same option block
                if not any(v[1] == text for v in valid_options):
                    valid_options.append((candidate, text))
            
            print(f"    [step_4_vehicle_selection] Filtered valid vehicle options: {[v[1] for v in valid_options]}")
            
            selected_option_text = None
            selected_locator = None
            match_type = None # "primary", "secondary", or "multiple_options"
            
            # 1. Search for primary E-Bike matches
            for candidate, text in valid_options:
                text_lower = text.lower()
                if any(kw in text_lower for kw in ebike_keywords):
                    selected_locator = candidate
                    selected_option_text = text
                    match_type = "E-Bike (Primary)"
                    break
            
            # 2. Search for secondary bicycle matches if no E-Bike was found
            if not selected_locator:
                for candidate, text in valid_options:
                    text_lower = text.lower()
                    if any(kw in text_lower for kw in bicycle_keywords):
                        selected_locator = candidate
                        selected_option_text = text
                        match_type = "Bicycle (Secondary)"
                        break
            
            # 3. Smart Heuristic: If more than 1 option is present, trigger anyway (something new opened up!)
            should_trigger = False
            if selected_locator:
                should_trigger = True
            elif len(valid_options) > 1:
                should_trigger = True
                # If no matching bike keyword, select the first option that isn't the standard one (usually own scooter/default)
                # But to be safe, we click the second option (the new one) or just click the first valid option.
                selected_locator = valid_options[-1][0] # Click the newly added option (usually at the end)
                selected_option_text = valid_options[-1][1]
                match_type = "Multiple Options Detected"

            if should_trigger:
                print(f"[+] SUCCESS! {match_type} found: '{selected_option_text}' in {city}! Total options: {[v[1] for v in valid_options]}")
                try:
                    selected_locator.click()
                except:
                    selected_locator.click(force=True)
                
                # Send notifications
                options_str = ", ".join([v[1] for v in valid_options])
                alert_msg = f"🚨 Just Eat Alert: New/Multiple options detected in {city}! Options: [{options_str}]. Script selected '{selected_option_text}' ({match_type}). Finish the application now."
                
                # Telegram
                tel_cfg = config["notifications"]["telegram"]
                if tel_cfg["enabled"]:
                    send_telegram_message(tel_cfg["bot_token"], tel_cfg["chat_id"], alert_msg)
                
                # WhatsApp
                wa_cfg = config["notifications"]["whatsapp_callmebot"]
                if wa_cfg["enabled"]:
                    send_callmebot(wa_cfg["phone"], wa_cfg["apikey"], alert_msg, make_call=False)
                    if wa_cfg["call_enabled"]:
                        call_text = f"Alert: Just Eat new options open in {city}."
                        send_callmebot(wa_cfg.get("call_phone", wa_cfg["phone"]), wa_cfg["apikey"], call_text, make_call=True)
                
                # Proceed to Final Step
                page.wait_for_timeout(1500)
                if proceed_btn.is_visible() and proceed_btn.is_enabled():
                    proceed_btn.click()
                
                # Keep browser open and return True to stop monitoring loop
                return True
            else:
                print(f"[-] E-Bike or Bicycle option not available in {city}. Available options were: {[v[1] for v in valid_options]}")
                return False
                
        elif step == "step_5":
            # If we reached Step 5 without finding E-Bike, go back to check vehicle options
            if not go_to_vehicle_step(page):
                print(f"[-] Reached Step 5 but failed to go back to Vehicle Selection. Assuming E-Bike not available.")
                return False
            
        elif step == "unknown":
            page.wait_for_timeout(1000)
            
    return False

# Main execution loop
def run_monitor():
    config = load_config()
    if not config:
        return
        
    print("========================================================")
    print("       JUST EAT E-BIKE COURIER POSITION MONITOR         ")
    print("========================================================")
    print(f"Cities to check: {', '.join(config['cities'])}")
    print(f"Check interval: {config['check_interval_seconds']} seconds")
    print("========================================================\n")

    # Clean up any leftover temp session directories from previous runs
    import glob
    for path in glob.glob("./justeat_session_*"):
        shutil.rmtree(path, ignore_errors=True)

    last_health_check_date = None

    with sync_playwright() as p:
        try:
            while True:
                # Check for daily health report at 7:00 PM Italian Time (19:00)
                try:
                    from zoneinfo import ZoneInfo
                    now_italy = datetime.now(ZoneInfo("Europe/Rome"))
                except Exception:
                    now_italy = datetime.now()
                
                if now_italy.hour == 19 and last_health_check_date != now_italy.date():
                    msg = "Just Eat E-Bike Automation Health Report:\n\n[ OK ] The script is running healthy and monitoring Pisa/Livorno onboarding forms."
                    print(f"\n[*] Sending daily health report to WhatsApp/Telegram: {msg}")
                    send_notification(msg, config)
                    last_health_check_date = now_italy.date()

                ebike_secured = False
                active_browser = None
                active_page = None
                
                for city in config["cities"]:
                    # Create a completely unique temp user data directory for each check
                    user_data_dir = f"./justeat_session_{city.lower()}_{int(time.time())}"
                    
                    print(f"\n[*] Launching isolated Chrome browser for {city}...")
                    headless_mode = os.environ.get("PLAYWRIGHT_HEADLESS", "false").lower() == "true"
                    browser = p.chromium.launch_persistent_context(
                        user_data_dir=user_data_dir,
                        headless=headless_mode,
                        no_viewport=not headless_mode,
                        viewport={'width': 1280, 'height': 800} if headless_mode else None,
                        args=["--start-maximized", "--disable-blink-features=AutomationControlled"]
                    )
                    
                    page = browser.pages[0] if browser.pages else browser.new_page()
                    Stealth().apply_stealth_sync(page)
                    
                    print(f"[*] Navigating to Just Eat Courier onboarding form...")
                    page.goto("https://justeat.it/en/courier/form", wait_until="load")
                    page.wait_for_timeout(3000)
                    handle_cookie_banner(page)
                    
                    # Run onboarding flow for this city
                    ebike_secured = process_flow_for_city(page, city, config)
                    
                    if ebike_secured:
                        # Keep track of the successful page and browser to prevent them from closing
                        active_browser = browser
                        active_page = page
                        break
                    else:
                        # Close the browser context immediately and clean directory
                        browser.close()
                        shutil.rmtree(user_data_dir, ignore_errors=True)
                
                if ebike_secured:
                    print("\n[+] E-Bike position detected and selected! Browser will remain open for manual completion.")
                    print("[*] Script monitoring paused. Press Ctrl+C in this terminal to exit when done.")
                    # Keep browser context alive indefinitely
                    while True:
                        active_page.wait_for_timeout(1000)
                else:
                    print(f"\n[-] E-Bike position not found in any cities. Retrying in {config['check_interval_seconds']} seconds...")
                    time.sleep(config["check_interval_seconds"])
                    
        except KeyboardInterrupt:
            print("\n[-] Monitoring stopped by user.")
        finally:
            if active_browser:
                active_browser.close()

if __name__ == "__main__":
    run_monitor()
