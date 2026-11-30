// SmartPOS — JavaScript hanya membantu tampilan.
// Validasi akhir (stok, harga, jumlah bayar) tetap dilakukan di server.

const money = (n) => 'Rp' + Number(n).toLocaleString('id-ID');

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text; // textContent: data tidak dijalankan sebagai HTML
  return node;
}

// ---------- Modal konfirmasi hapus ----------
function setupDeleteModal() {
  const modal = document.getElementById('confirm-delete');
  if (!modal) return;
  modal.addEventListener('show.bs.modal', (event) => {
    const trigger = event.relatedTarget;
    if (!trigger) return;
    document.getElementById('confirm-delete-form').action = trigger.dataset.action;
    document.getElementById('confirm-delete-title').textContent = `Hapus ${trigger.dataset.kind.toLowerCase()}?`;
    document.getElementById('confirm-delete-text').textContent =
      `${trigger.dataset.kind} "${trigger.dataset.name}" akan dihapus permanen.`;
  });
}

// ---------- Kasir ----------
function setupCashier() {
  const form = document.getElementById('checkout-form');
  if (!form) return;

  const buttons = document.querySelectorAll('.product-choice');
  const list = document.getElementById('cart-items');
  const totalEl = document.getElementById('cart-total');
  const changeEl = document.getElementById('cart-change');
  const dataEl = document.getElementById('cart-data');
  const payment = document.getElementById('payment');
  const submit = document.getElementById('checkout-submit');
  const search = document.getElementById('product-search');
  const emptySearch = document.getElementById('product-empty');

  const cart = {}; // id -> {id, name, price, qty, stock}
  const total = () => Object.values(cart).reduce((sum, i) => sum + i.price * i.qty, 0);

  function qtyButton(label, action, id, ariaLabel, disabled) {
    const b = el('button', 'btn btn-outline-secondary btn-sm qty-btn', label);
    b.type = 'button';
    b.dataset.action = action;
    b.dataset.id = id;
    b.setAttribute('aria-label', ariaLabel);
    b.disabled = disabled;
    return b;
  }

  function updatePayment() {
    const t = total();
    const paid = payment.value === '' ? null : Number(payment.value);
    const hasItems = Object.keys(cart).length > 0;
    changeEl.classList.remove('change-short');
    if (paid === null || !hasItems) {
      changeEl.textContent = money(0);
    } else if (paid < t) {
      changeEl.textContent = `Kurang ${money(t - paid)}`;
      changeEl.classList.add('change-short');
    } else {
      changeEl.textContent = money(paid - t);
    }
    submit.disabled = !hasItems || paid === null || !Number.isInteger(paid) || paid < t;
  }

  function draw() {
    list.replaceChildren();
    const items = Object.values(cart);
    if (!items.length) {
      list.append(el('p', 'empty', 'Keranjang kosong. Klik produk untuk menambahkan.'));
    }
    items.forEach((i) => {
      const row = el('div', 'cart-line');
      const info = el('div');
      info.append(el('div', 'cart-line-name', i.name), el('div', 'cell-sub', `${money(i.price)} / item`));
      const controls = el('div', 'cart-line-controls');
      const remove = el('button', 'btn btn-link btn-sm text-danger cart-remove', 'Hapus');
      remove.type = 'button';
      remove.dataset.action = 'remove';
      remove.dataset.id = i.id;
      remove.setAttribute('aria-label', `Hapus ${i.name} dari keranjang`);
      controls.append(
        qtyButton('−', 'dec', i.id, `Kurangi jumlah ${i.name}`, false),
        el('span', 'qty', String(i.qty)),
        qtyButton('+', 'inc', i.id, `Tambah jumlah ${i.name}`, i.qty >= i.stock),
        remove,
      );
      row.append(info, el('div', 'cart-line-sub', money(i.price * i.qty)), controls);
      list.append(row);
    });
    totalEl.textContent = money(total());
    dataEl.value = items.map((i) => `${i.id}:${i.qty}`).join(',');
    updatePayment();
  }

  buttons.forEach((b) => b.addEventListener('click', () => {
    const id = b.dataset.id;
    if (!cart[id]) {
      cart[id] = { id, name: b.dataset.name, price: Number(b.dataset.price), qty: 0, stock: Number(b.dataset.stock) };
    }
    if (cart[id].qty < cart[id].stock) cart[id].qty++;
    draw();
  }));

  list.addEventListener('click', (e) => {
    const target = e.target.closest('button[data-action]');
    if (!target) return;
    const item = cart[target.dataset.id];
    if (!item) return;
    if (target.dataset.action === 'inc' && item.qty < item.stock) item.qty++;
    if (target.dataset.action === 'dec') item.qty--;
    if (target.dataset.action === 'remove' || item.qty <= 0) delete cart[item.id];
    draw();
  });

  document.querySelectorAll('[data-cash]').forEach((b) => b.addEventListener('click', () => {
    payment.value = b.dataset.cash === 'exact' ? total() : b.dataset.cash;
    updatePayment();
  }));
  payment.addEventListener('input', updatePayment);

  if (search) {
    search.addEventListener('input', () => {
      const keyword = search.value.trim().toLowerCase();
      let shown = 0;
      buttons.forEach((b) => {
        const match = !keyword || b.dataset.name.toLowerCase().includes(keyword) || b.dataset.code.toLowerCase().includes(keyword);
        b.hidden = !match;
        if (match) shown++;
      });
      emptySearch.classList.toggle('d-none', shown > 0);
    });
  }

  form.addEventListener('submit', (e) => {
    if (!Object.keys(cart).length) {
      e.preventDefault();
      alert('Keranjang masih kosong.');
    }
  });

  draw();
}

document.addEventListener('DOMContentLoaded', () => {
  setupDeleteModal();
  setupCashier();
});
