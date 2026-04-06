# sms/utils.py — NextSMS API v2 integration
import logging
import requests
import base64
from django.conf import settings
from django.utils.timezone import now

try:
    from sms.models import SentSMS
except Exception:
    SentSMS = None


# --- Settings ---
BASE_URL = getattr(settings, "NEXTSMS_BASE_URL", "https://messaging-service.co.tz")
SEND_PATH = getattr(settings, "NEXTSMS_SEND_PATH", "/api/sms/v2/text/single")
SEND_MULTI_PATH = getattr(settings, "NEXTSMS_SEND_MULTI_PATH", "/api/sms/v2/text/multi")
REPORTS_PATH = getattr(settings, "NEXTSMS_STATUS_PATH", "/api/v2/reports")
BALANCE_PATH = getattr(settings, "NEXTSMS_BALANCE_PATH", "/api/account/balance")

VERIFY_SSL = getattr(settings, "NEXTSMS_VERIFY_SSL", True)
SENDER_ID = getattr(settings, "NEXTSMS_SENDER_ID", "KIZITA SOFT")

TOKEN = getattr(settings, "NEXTSMS_API_TOKEN", "")
USERNAME = getattr(settings, "NEXTSMS_USERNAME", "")
PASSWORD = getattr(settings, "NEXTSMS_PASSWORD", "")


# --- Helpers ---
def _url(path):
    return f"{BASE_URL.rstrip('/')}/{path.lstrip('/')}"

def _auth_headers():
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    elif USERNAME and PASSWORD:
        token = base64.b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    else:
        raise RuntimeError("NextSMS credentials not configured.")
    return headers

def _normalize_number(msisdn):
    msisdn = str(msisdn).strip().replace(" ", "")
    if msisdn.startswith("+"):
        return msisdn[1:]
    if msisdn.startswith("0"):
        return "255" + msisdn[1:]
    if msisdn.startswith("00"):
        return msisdn[2:]
    return msisdn


# --- Send single message ---
def send_sms(to, message, member=None, reference="church-app", sender_user=None, sender_name="", street_name=""):
    try:
        headers = _auth_headers()
    except Exception as e:
        logging.error("Auth error: %s", e)
        return {"success": False, "error": str(e)}

    payload = {
        "from": SENDER_ID,
        "to": _normalize_number(to),
        "text": message,
        "flash": 0,
        "reference": reference,
    }

    try:
        resp = requests.post(_url(SEND_PATH), json=payload, headers=headers, verify=VERIFY_SSL, timeout=30)
        data = resp.json()
    except Exception as e:
        logging.error("Send error: %s", e)
        return {"success": False, "error": str(e)}

    success = resp.status_code in (200, 201)
    message_id = ""
    try:
        message_id = data.get("messages", [{}])[0].get("id", "")
    except Exception:
        pass

    if SentSMS and success and member:
        try:
            SentSMS.objects.create(
                recipient=member,
                phone_number=_normalize_number(to),
                message=message,
                request_id=message_id,
                status="PENDING",
                sent_at=now(),
                sender_user=sender_user,
                sender_name=sender_name,
                street_name=street_name,
            )
        except Exception as e:
            logging.warning("Could not save SentSMS: %s", e)

    return {"success": success, "status_code": resp.status_code, "data": data}


# --- Send multiple SMS ---
def send_bulk_sms(messages):
    """
    messages: list of dicts -> [{"to": "2557xxxxxxx", "text": "Hello!"}, ...]
    """
    try:
        headers = _auth_headers()
    except Exception as e:
        return {"success": False, "error": str(e)}

    formatted = [
        {"from": SENDER_ID, "to": _normalize_number(m["to"]), "text": m["text"], "flash": 0, "reference": m.get("ref", "church-app")}
        for m in messages
    ]

    payload = {"messages": formatted}

    try:
        resp = requests.post(_url(SEND_MULTI_PATH), json=payload, headers=headers, verify=VERIFY_SSL, timeout=30)
        data = resp.json()
        return {"success": resp.ok, "status_code": resp.status_code, "data": data}
    except Exception as e:
        return {"success": False, "error": str(e)}


# --- Check delivery reports ---
def check_sms_status(message_id=None, to=None):
    try:
        headers = _auth_headers()
    except Exception as e:
        return {"success": False, "error": str(e)}

    params = {}
    if message_id:
        params["messageId"] = message_id
    if to:
        params["to"] = _normalize_number(to)

    try:
        resp = requests.get(_url(REPORTS_PATH), headers=headers, params=params, verify=VERIFY_SSL, timeout=30)
        data = resp.json()
        return {"success": resp.ok, "status_code": resp.status_code, "data": data}
    except Exception as e:
        return {"success": False, "error": str(e)}


# --- Check account balance ---
def check_sms_balance():
    """
    Fetches SMS balance from NextSMS API (v2 or v1 depending on your config).
    Returns numeric or dict error safely.
    """
    try:
        headers = _auth_headers()
    except Exception as e:
        return f"Auth Error: {e}"

    balance_url = _url(BALANCE_PATH)

    try:
        resp = requests.get(balance_url, headers=headers, verify=VERIFY_SSL, timeout=30)
        if resp.ok:
            try:
                data = resp.json()
            except ValueError:
                return resp.text

            # Normalize key differences between API versions
            if isinstance(data, dict):
                if "balance" in data:
                    return data["balance"]
                if "credit" in data:
                    return data["credit"]
                if "sms_balance" in data:
                    return data["sms_balance"]
                if "data" in data and isinstance(data["data"], dict):
                    return data["data"].get("balance") or data["data"].get("sms_balance")
            return data

        # Common 404 handler for wrong endpoint
        if resp.status_code == 404:
            return {"error": "API 404 — wrong balance endpoint. Try /api/v2/balance"}
        return {"error": f"API {resp.status_code}", "body": resp.text}

    except requests.RequestException as e:
        return {"error": str(e)}
