# payments/chapa.py
"""
Chapa Payment Gateway integration.

Architecture note:
- Chapa supports ONE sub-account per transaction (not multiple).
- For single-vendor orders: use split payment → money goes directly to company.
- For multi-vendor orders: payment goes to Qine's main account → payouts via Transfer API.
"""
import requests
from django.conf import settings


def initialize_chapa_payment(
    amount, email, tx_ref,
    first_name="", last_name="", phone_number="",
    subaccount_id=None, split_type=None, split_value=None,
    callback_url=None, return_url=None
):
    """
    Initialize a Chapa payment via direct REST API.
    """
    secret_key = settings.CHAPA_CONFIG["SECRET_KEY"]
    url = "https://api.chapa.co/v1/transaction/initialize"
    headers = {
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }
    
    payload = dict(
        amount=str(amount),
        currency="ETB",
        email=email,
        phone_number=phone_number,
        first_name=first_name,
        last_name=last_name,
        tx_ref=tx_ref,
        callback_url=callback_url or settings.CHAPA_CONFIG["CALLBACK_URL"],
        return_url=return_url or settings.CHAPA_CONFIG["RETURN_URL"],
        customization={
            "title": "Qine Checkout",
            "description": "Payment",
        },
    )

    # Attach sub-account if single-vendor order
    if subaccount_id:
        payload["subaccounts"] = {"id": subaccount_id}
        if split_type and split_value is not None:
            payload["subaccounts"]["split_type"] = split_type
            payload["subaccounts"]["split_value"] = split_value

    resp = requests.post(url, json=payload, headers=headers)
    return resp.json()


def verify_chapa_payment(tx_ref):
    """Verify payment directly via Chapa REST API (bypasses SDK .verify())."""
    secret_key = settings.CHAPA_CONFIG["SECRET_KEY"]
    url = f"https://api.chapa.co/v1/transaction/verify/{tx_ref}"
    headers = {"Authorization": f"Bearer {secret_key}"}
    resp = requests.get(url, headers=headers)
    return resp.json()


def create_chapa_subaccount(business_name, account_name, bank_code, account_number,
                            split_type="percentage", split_value=0.025):
    """
    Create a Chapa sub-account for a sister company.
    split_value=0.025 means Qine keeps 2.5%, company gets 97.5%.
    Returns the subaccount_id on success.
    """
    secret_key = settings.CHAPA_CONFIG["SECRET_KEY"]
    url = "https://api.chapa.co/v1/subaccount"
    headers = {
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "business_name": business_name,
        "account_name": account_name,
        "bank_code": bank_code,
        "account_number": account_number,
        "split_type": split_type,
        "split_value": split_value,
    }
    resp = requests.post(url, json=payload, headers=headers)
    return resp.json()


def get_bank_list():
    """Get list of supported banks from Chapa."""
    secret_key = settings.CHAPA_CONFIG["SECRET_KEY"]
    url = "https://api.chapa.co/v1/banks"
    headers = {"Authorization": f"Bearer {secret_key}"}
    resp = requests.get(url, headers=headers)
    return resp.json()


def execute_transfer(account_name, account_number, bank_code, amount, reference):
    """
    Transfer money from Qine's main account to a bank account.
    Used for multi-vendor payout execution.
    """
    secret_key = settings.CHAPA_CONFIG["SECRET_KEY"]
    url = "https://api.chapa.co/v1/transfers"
    headers = {
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "account_name": account_name,
        "account_number": account_number,
        "bank_code": bank_code,
        "amount": str(amount),
        "currency": "ETB",
        "reference": reference,
    }
    resp = requests.post(url, json=payload, headers=headers)
    return resp.json()
