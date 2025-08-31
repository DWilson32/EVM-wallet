import os, traceback, logging
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, PlainTextResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from mnemonic import Mnemonic
from eth_account import Account
from bip32utils import BIP32Key
from web3 import Web3, exceptions
from dotenv import load_dotenv
from pydantic import BaseModel

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# === Paths setup ===
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")

# === FastAPI App ===
app = FastAPI()

# Serve static files
if os.path.isdir(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Jinja2 template engine
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# === Wallet setup ===
MNEMONIC_GEN = Mnemonic("english")
session_wallet = {}

def derive_eth_from_seed(seed: bytes):
    """Derive Ethereum address & private key from seed (BIP44 path)."""
    master = BIP32Key.fromEntropy(seed)
    eth_key = (master
               .ChildKey(44 + 0x80000000)
               .ChildKey(60 + 0x80000000)
               .ChildKey(0 + 0x80000000)
               .ChildKey(0)
               .ChildKey(0))
    priv_key_hex = eth_key.PrivateKey().hex()
    acct = Account.from_key(priv_key_hex)
    return acct.address, priv_key_hex

# === Infura Setup ===
NETWORK = os.getenv("ETH_NETWORK", "sepolia").lower()  # mainnet / sepolia / holesky
INFURA_API_KEY = os.getenv("INFURA_API_KEY")

INFURA_URLS = {
    "mainnet": f"https://mainnet.infura.io/v3/{INFURA_API_KEY}",
    "sepolia": f"https://sepolia.infura.io/v3/{INFURA_API_KEY}",
    "holesky": f"https://holesky.infura.io/v3/{INFURA_API_KEY}"
}

RPC_URL = INFURA_URLS.get(NETWORK, INFURA_URLS["sepolia"])
w3 = Web3(Web3.HTTPProvider(RPC_URL))

def verify_connection():
    """Verify connection before doing any blockchain operation."""
    try:
        if not w3.is_connected():
            return False, "❌ Not connected to Ethereum"
        _ = w3.eth.chain_id  # force a call
        return True, "✅ Connected to Ethereum"
    except Exception as e:
        return False, f"❌ Connection failed: {e}"

# Test connection on startup
ok, msg = verify_connection()
if ok:
    logger.info(f"{msg} ({NETWORK}, Chain ID: {w3.eth.chain_id})")
else:
    logger.error(msg)

# === Routes ===

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    try:
        return templates.TemplateResponse("index.html", {"request": request})
    except Exception:
        return PlainTextResponse(
            f"index.html not found in {TEMPLATES_DIR}\n\n{traceback.format_exc()}",
            status_code=500
        )

@app.get("/dashboard", response_class=HTMLResponse)
async def wallet_dashboard(request: Request):
    return templates.TemplateResponse("wallet-dashboard.html", {"request": request})

@app.post("/generate_wallet")
async def generate_wallet():
    try:
        mnemonic = MNEMONIC_GEN.generate(128)
        seed = MNEMONIC_GEN.to_seed(mnemonic, passphrase="")
        eth_address, eth_priv = derive_eth_from_seed(seed)

        session_wallet["mnemonic"] = mnemonic
        session_wallet["eth_address"] = eth_address
        session_wallet["eth_priv"] = eth_priv

        return JSONResponse({
            "seed": mnemonic,
            "address": eth_address,
            "private_key": eth_priv
        })
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)

@app.post("/restore_wallet")
async def restore_wallet(request: Request, mnemonic: str = Form(...)):
    try:
        mnemonic = mnemonic.strip().lower()
        if not MNEMONIC_GEN.check(mnemonic):
            return templates.TemplateResponse("index.html", {
                "request": request,
                "error": "Invalid mnemonic phrase."
            })
        
        seed = MNEMONIC_GEN.to_seed(mnemonic, passphrase="")
        eth_address, eth_priv = derive_eth_from_seed(seed)

        session_wallet["mnemonic"] = mnemonic
        session_wallet["eth_address"] = eth_address
        session_wallet["eth_priv"] = eth_priv

        return RedirectResponse(url="/transaction", status_code=303)
    except Exception as e:
        return templates.TemplateResponse("index.html", {
            "request": request,
            "error": f"Error restoring wallet: {str(e)}"
        })

@app.get("/transaction", response_class=HTMLResponse)
async def transaction_dashboard(request: Request):
    if "eth_address" not in session_wallet:
        return RedirectResponse(url="/", status_code=303)

    balance_eth = "N/A"
    network_status = "N/A"
    chain_id = "N/A"
    ok, msg = verify_connection()
    if ok:
        try:
            logger.info(f"Connecting to RPC URL: {w3.provider.endpoint_uri}")
            
            balance_wei = w3.eth.get_balance(session_wallet["eth_address"])
            balance_eth = w3.from_wei(balance_wei, "ether")
            network_status = "Connected"
            chain_id = w3.eth.chain_id
        except Exception as e:
            logger.error(f"Error fetching ETH balance: {e}")
            network_status = f"Connection failed: {e}"
    else:
        logger.error(msg)
        network_status = msg

    return templates.TemplateResponse("transaction.html", {
        "request": request,
        "address": session_wallet["eth_address"],
        "mnemonic": session_wallet.get("mnemonic", ""),
        "private_key": session_wallet.get("eth_priv", ""),
        "balance": balance_eth,
        "network": NETWORK,
        "network_status": network_status,
        "chain_id": chain_id
    })

@app.get("/wallet_balance")
async def wallet_balance():
    if "eth_address" not in session_wallet:
        return JSONResponse({"error": "No wallet loaded"}, status_code=404)

    ok, msg = verify_connection()
    if not ok:
        return JSONResponse({"error": msg}, status_code=500)

    try:
        balance_wei = w3.eth.get_balance(session_wallet["eth_address"])
        balance_eth = w3.from_wei(balance_wei, "ether")
        return JSONResponse({
            "address": session_wallet["eth_address"],
            "balance": str(balance_eth),
            "network": NETWORK,
            "chain_id": w3.eth.chain_id
        })
    except Exception as e:
        logger.error(f"Error fetching balance: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)

@app.get("/gas_price")
async def get_gas_price():
    if not w3.is_connected():
        return JSONResponse({"error": "Not connected to Ethereum network"}, status_code=500)
    try:
        gas_price_wei = w3.eth.gas_price
        gas_price_gwei = w3.from_wei(gas_price_wei, 'gwei')
        return JSONResponse({"gas_price": str(gas_price_gwei)})
    except Exception as e:
        logger.error(f"Error fetching gas price: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


# A Pydantic model to define the expected request body from the frontend
class TransactionData(BaseModel):
    to_address: str
    amount: float

@app.post("/send_transaction")
async def send_transaction(tx_data: TransactionData):
    # Check if a wallet is loaded
    if "eth_address" not in session_wallet or "eth_priv" not in session_wallet:
        return JSONResponse({"error": "No wallet or private key loaded"}, status_code=400)

    # Check connection to the Ethereum network
    if not w3.is_connected():
        return JSONResponse({"error": "Not connected to Ethereum network"}, status_code=500)

    # Convert values to correct types (wei, checksum address)
    try:
        to_address_checksum = w3.to_checksum_address(tx_data.to_address)
        amount_wei = w3.to_wei(tx_data.amount, 'ether')
    except exceptions.InvalidAddress as e:
        return JSONResponse({"error": "Invalid recipient address"}, status_code=400)
    except Exception as e:
        return JSONResponse({"error": f"Invalid amount: {e}"}, status_code=400)

    try:
        # Get the latest transaction count (nonce)
        nonce = w3.eth.get_transaction_count(session_wallet["eth_address"])
        
        # Get the current estimated gas price from the network and add a 20% buffer
        current_gas_price_wei = w3.eth.gas_price
        buffered_gas_price_wei = int(current_gas_price_wei * 1.2) # Adding 20% buffer

        # Build the transaction
        tx = {
            'nonce': nonce,
            'to': to_address_checksum,
            'value': amount_wei,
            'gas': 21000, # Standard gas limit for ETH transfer
            'gasPrice': buffered_gas_price_wei,
            'chainId': w3.eth.chain_id,
        }
        
        # Sign the transaction with the private key
        signed_tx = w3.eth.account.sign_transaction(tx, session_wallet["eth_priv"])
        
        # Send the signed transaction to the blockchain
        tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        
        # Return the transaction hash to the frontend
        return JSONResponse({
            "success": True, 
            "message": "Transaction sent successfully!", 
            "tx_hash": tx_hash.hex()
        })
    except exceptions.InsufficientData as e:
        return JSONResponse({"error": "Insufficient funds to send transaction"}, status_code=400)
    except Exception as e:
        logger.error(f"Transaction failed: {e}")
        return JSONResponse({"error": f"Transaction failed: {e}"}, status_code=500)

@app.get("/clear_session")
async def clear_session():
    global session_wallet
    session_wallet = {}
    return RedirectResponse(url="/", status_code=303)

@app.get("/wallet_info")
async def get_wallet_info():
    if "eth_address" not in session_wallet:
        return JSONResponse({"error": "No wallet loaded"}, status_code=404)
    
    return JSONResponse({
        "address": session_wallet["eth_address"],
        "network": NETWORK,
        "has_mnemonic": "mnemonic" in session_wallet,
        "has_private_key": "eth_priv" in session_wallet
    })
