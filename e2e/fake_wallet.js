// Фейковый кошелёк для E2E-тестов вместо MetaMask (стандарты EIP-1193 и EIP-6963).
// Транзакции отправляются в симулятор блокчейна: POST /api/simulator/transactions.
// Поведение настраивается из теста через window.__fakeWallet.
(() => {
  const SEPOLIA = "0xaa36a7";
  const wallet = {
    account: "0x2222222222222222222222222222222222222222",
    chainId: SEPOLIA,
    rejectConnect: false,
    rejectPayment: false,
    underpay: false, // отправить половину суммы
    revert: false, // транзакция reverted
    replayHash: null, // вернуть уже использованный хэш
    delayMs: 400,
    calls: [],
    lastHash: null,
  };
  window.__fakeWallet = wallet;

  const listeners = {};
  const emit = (event, value) => (listeners[event] || []).forEach((cb) => cb(value));
  const rpcError = (code, message) => Object.assign(new Error(message), { code });
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  async function sendTransaction(tx) {
    await sleep(wallet.delayMs);
    if (wallet.rejectPayment) throw rpcError(4001, "User rejected the request.");
    if (wallet.replayHash) return (wallet.lastHash = wallet.replayHash);
    let value = BigInt(tx.value);
    if (wallet.underpay) value = value / 2n;
    const response = await fetch("/api/simulator/transactions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        from: tx.from,
        to: tx.to,
        value: "0x" + value.toString(16),
        chain_id: parseInt(wallet.chainId, 16),
        revert: wallet.revert,
      }),
    });
    if (!response.ok) throw rpcError(-32603, "Симулятор блокчейна недоступен");
    const { hash } = await response.json();
    wallet.lastHash = hash;
    return hash;
  }

  const provider = {
    isMetaMask: true,
    isFakeWallet: true,
    async request({ method, params = [] }) {
      wallet.calls.push(method);
      switch (method) {
        case "eth_requestAccounts":
          await sleep(wallet.delayMs);
          if (wallet.rejectConnect) throw rpcError(4001, "User rejected the request.");
          return [wallet.account];
        case "eth_accounts":
          return [wallet.account];
        case "eth_chainId":
          return wallet.chainId;
        case "wallet_switchEthereumChain":
          wallet.chainId = params[0].chainId.toLowerCase();
          emit("chainChanged", wallet.chainId);
          return null;
        case "wallet_addEthereumChain":
          wallet.chainId = params[0].chainId.toLowerCase();
          return null;
        case "eth_sendTransaction":
          return sendTransaction(params[0]);
        default:
          throw rpcError(4200, `Метод ${method} не поддерживается фейковым кошельком`);
      }
    },
    on(event, cb) {
      (listeners[event] ||= []).push(cb);
    },
    removeListener(event, cb) {
      listeners[event] = (listeners[event] || []).filter((x) => x !== cb);
    },
  };

  window.ethereum = provider;

  // EIP-6963
  const announce = () =>
    window.dispatchEvent(
      new CustomEvent("eip6963:announceProvider", {
        detail: Object.freeze({
          info: { uuid: "e2e-fake-wallet", name: "MetaMask (E2E fake)", icon: "data:,", rdns: "io.metamask" },
          provider,
        }),
      })
    );
  window.addEventListener("eip6963:requestProvider", announce);
  announce();
})();
