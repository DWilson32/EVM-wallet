🔐 EVM Wallet

A lightweight Ethereum Virtual Machine (EVM) compatible wallet built to work seamlessly with the Sepolia Testnet by default.
Users can easily switch to any supported EVM network by updating the .env file.

🚀 Features

🌐 Default network: Sepolia Testnet

🔄 Switch networks via .env (Mainnet, Testnets, or custom RPCs)

💳 Create and manage wallets (HD wallet support)

📤 Build and broadcast transactions

🔑 Export seed phrase for backup and recovery

⚙️ Installation

Clone the repository:-
git clone https://github.com/yourusername/evm-wallet.git
cd evm-wallet

Install dependencies:-
npm install

You can change NETWORK and RPC_URL to connect with Mainnet, Polygon, BSC, Arbitrum, or any other EVM-compatible chain from the .env file.

Common operations:
--Generate new wallet
--Export seed phrase
--Check balance
--Send transactions
--Switch networks via .env


📌 Notes

By default, it runs on Sepolia Testnet.
Make sure you have test SepoliaETH. in your wallet for the network you’re using.
Keep your .env file private and never commit it to GitHub.
