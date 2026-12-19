import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import {
  Activity,
  ArrowDownUp,
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  Boxes,
  Check,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Clock3,
  ExternalLink,
  Leaf,
  ListFilter,
  LockKeyhole,
  Menu,
  Minus,
  Package,
  PackageCheck,
  Plus,
  Radio,
  Recycle,
  RefreshCw,
  Search,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  UserRound,
  Wifi,
  WifiOff,
  X,
  type LucideIcon,
} from 'lucide-react';
import { api, ApiError, edgeAgentConfigured, type Category, type EdgeAgentStatus, type InventoryAvailability, type InventoryItem, type Order, type SortingEvent } from './api';
import { categoryInfo, displayCategory, MATERIAL_CATEGORIES } from './catalog';

type ViewName = 'marketplace' | 'admin' | 'orders';
type CartLine = { category: string; quantity: number };
type ToastMessage = { text: string; tone: 'success' | 'error' | 'info' };

const CART_STORAGE_KEY = 'reloop-cart-v1';

function readSavedCart(): CartLine[] {
  try {
    const data = JSON.parse(localStorage.getItem(CART_STORAGE_KEY) || '[]') as CartLine[];
    return Array.isArray(data) ? data.filter((line) => typeof line.category === 'string' && Number.isInteger(line.quantity) && line.quantity > 0) : [];
  } catch {
    return [];
  }
}

function formatDate(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '—' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function shortId(id: string): string {
  return id.length > 14 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id;
}

function CategoryIcon({ icon: Icon, size = 24 }: { icon: LucideIcon; size?: number }) {
  return <Icon size={size} strokeWidth={1.7} aria-hidden="true" />;
}

function MaterialImage({ category, className = '' }: { category: string; className?: string }) {
  const meta = categoryInfo(category);
  const [failed, setFailed] = useState(!meta.image);
  useEffect(() => setFailed(!meta.image), [meta.image]);
  return (
    <div className={`material-image ${meta.tone} ${className}`}>
      {!failed && <img src={meta.image} alt={`Representative placeholder image for ${category}`} loading="lazy" onError={() => setFailed(true)} />}
      <div className="material-image-fallback"><CategoryIcon icon={meta.icon} size={42} /><span>{meta.eyebrow}</span></div>
      <span className="image-caption">Representative image</span>
    </div>
  );
}

function EmptyState({ icon: Icon, title, body, action }: { icon: LucideIcon; title: string; body: string; action?: ReactNode }) {
  return <div className="empty-state"><span className="empty-icon"><Icon size={24} /></span><h3>{title}</h3><p>{body}</p>{action}</div>;
}

function StatusPill({ label, tone = 'neutral' }: { label: string; tone?: 'good' | 'warn' | 'bad' | 'neutral' }) {
  return <span className={`status-pill ${tone}`}><span className="status-dot" />{label}</span>;
}

function Header({
  view,
  setView,
  search,
  setSearch,
  cartCount,
  openCart,
  onSearch,
}: {
  view: ViewName;
  setView: (view: ViewName) => void;
  search: string;
  setSearch: (value: string) => void;
  cartCount: number;
  openCart: () => void;
  onSearch: (event: FormEvent) => void;
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const selectView = (next: ViewName) => { setView(next); setMobileMenuOpen(false); window.scrollTo({ top: 0, behavior: 'smooth' }); };
  return (
    <>
      <div className="topline"><span><Leaf size={14} /> Recovered materials, ready for another cycle</span><span className="topline-note">Inventory and order records are provided by the live backend</span></div>
      <header className="site-header">
        <button className="brand" onClick={() => selectView('marketplace')} aria-label="ReLoop home">
          <span className="brand-mark"><Recycle size={25} /></span><span className="brand-copy"><strong>reloop</strong><small>materials marketplace</small></span>
        </button>
        <nav className={`main-nav ${mobileMenuOpen ? 'open' : ''}`} aria-label="Main navigation">
          <button className={view === 'marketplace' ? 'active' : ''} onClick={() => selectView('marketplace')}>Marketplace</button>
          <button className={view === 'admin' ? 'active' : ''} onClick={() => selectView('admin')}>Operations</button>
          <button className={view === 'orders' ? 'active' : ''} onClick={() => selectView('orders')}>Orders</button>
        </nav>
        <form className="header-search" onSubmit={onSearch} role="search">
          <Search size={18} aria-hidden="true" />
          <input aria-label="Search recovered materials" placeholder="Search materials, categories…" value={search} onChange={(event) => setSearch(event.target.value)} />
          {search && <button type="button" className="search-clear" aria-label="Clear search" onClick={() => setSearch('')}><X size={15} /></button>}
          <button className="search-submit" aria-label="Search"><ArrowRight size={18} /></button>
        </form>
        <div className="header-actions">
          <button className="icon-action account-action" onClick={() => selectView('orders')} aria-label="Account and order history" title="Account & orders"><UserRound size={21} /><span>Account</span></button>
          <button className="icon-action trolley-action" onClick={openCart} aria-label={`Shopping trolley, ${cartCount} items`} title="Shopping trolley"><ShoppingCart size={22} /><span>Cart</span>{cartCount > 0 && <b className="cart-count">{cartCount}</b>}</button>
          <button className="mobile-menu-button" onClick={() => setMobileMenuOpen((open) => !open)} aria-label="Toggle menu">{mobileMenuOpen ? <X /> : <Menu />}</button>
        </div>
      </header>
    </>
  );
}

function MaterialCard({
  category,
  stockCount,
  addedDate,
  onDetails,
  onAdd,
}: {
  category: string;
  stockCount: number;
  addedDate?: string;
  onDetails: () => void;
  onAdd: () => void;
}) {
  const meta = categoryInfo(category);
  return (
    <article className="material-card">
      <button className="image-button" onClick={onDetails} aria-label={`View ${displayCategory(category)} details`}><MaterialImage category={category} /></button>
      <div className="material-card-content">
        <div className="card-eyebrow"><span>{meta.eyebrow}</span>{addedDate && <span className="new-label">NEW</span>}</div>
        <h3>Recovered {displayCategory(category)}</h3>
        <p className="card-subtitle">Sorted stock · ungraded material</p>
        <div className="card-data-row"><span>Price</span><strong>On request</strong></div>
        <div className="card-data-row"><span>Available</span><strong>{stockCount} {stockCount === 1 ? 'unit' : 'units'}</strong></div>
        <div className="card-data-row"><span>Condition</span><strong>Not graded</strong></div>
        {addedDate && <p className="recent-date"><Clock3 size={13} /> Added {formatDate(addedDate)}</p>}
        <div className="card-buttons">
          <button className="button button-light" onClick={onDetails}>View details</button>
          <button className="button button-orange" onClick={onAdd} disabled={stockCount < 1}><Plus size={16} /> Add to cart</button>
        </div>
      </div>
    </article>
  );
}

function ProductDetailsDialog({
  category,
  items,
  onClose,
  onAdd,
}: {
  category: string;
  items: InventoryItem[];
  onClose: () => void;
  onAdd: (quantity: number) => void;
}) {
  const meta = categoryInfo(category);
  const [quantity, setQuantity] = useState(1);
  const available = items.filter((item) => item.availability === 'available');
  useEffect(() => setQuantity(1), [category]);
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="product-dialog" role="dialog" aria-modal="true" aria-labelledby="product-dialog-title">
        <button className="close-button" onClick={onClose} aria-label="Close product details"><X /></button>
        <div className="dialog-image"><MaterialImage category={category} /></div>
        <div className="dialog-copy">
          <div className="eyebrow">{meta.eyebrow} <span>· recovered material</span></div>
          <h2 id="product-dialog-title">Recovered {displayCategory(category)}</h2>
          <p className="dialog-description">{meta.description}</p>
          <div className="quote-panel"><span>Pricing</span><strong>Price on request</strong><small>The backend does not currently store price or payment details.</small></div>
          <div className="spec-grid">
            <div><span>Available stock</span><strong>{available.length} units</strong></div>
            <div><span>Condition</span><strong>Not graded</strong></div>
            <div><span>Listing source</span><strong>Sorting inventory</strong></div>
            <div><span>Sort status</span><strong>Successful record</strong></div>
          </div>
          <div className="item-reference-list">
            <strong>Recorded stock items</strong>
            {available.length === 0 ? <p>No available items in this category right now.</p> : available.slice(0, 3).map((item) => <span key={item.item_id}><Package size={14} /> {shortId(item.item_id)} <small>Added {formatDate(item.created_at)}</small></span>)}
            {available.length > 3 && <small>+ {available.length - 3} more recorded items</small>}
          </div>
          <div className="dialog-buy-row">
            <div className="quantity-control" aria-label="Quantity">
              <button onClick={() => setQuantity((value) => Math.max(1, value - 1))} disabled={quantity <= 1} aria-label="Decrease quantity"><Minus size={15} /></button>
              <strong>{quantity}</strong>
              <button onClick={() => setQuantity((value) => Math.min(available.length, value + 1))} disabled={quantity >= available.length} aria-label="Increase quantity"><Plus size={15} /></button>
            </div>
            <button className="button button-orange button-wide" onClick={() => onAdd(quantity)} disabled={available.length === 0}><ShoppingCart size={17} /> Add to cart</button>
          </div>
          <p className="small-disclaimer"><ShieldCheck size={14} /> Stock is reserved only when an order is placed. No payment or shipping service is connected.</p>
        </div>
      </section>
    </div>
  );
}

function CartDrawer({
  cart,
  inventory,
  onChange,
  onClose,
  onCheckout,
  busy,
}: {
  cart: CartLine[];
  inventory: InventoryItem[];
  onChange: (category: string, quantity: number) => void;
  onClose: () => void;
  onCheckout: () => void;
  busy: boolean;
}) {
  const availableCount = (category: string) => inventory.filter((item) => item.category === category && item.availability === 'available').length;
  const totalItems = cart.reduce((sum, line) => sum + line.quantity, 0);
  return (
    <div className="drawer-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <aside className="cart-drawer" role="dialog" aria-modal="true" aria-labelledby="cart-title">
        <div className="drawer-header"><div><span className="eyebrow">YOUR SELECTION</span><h2 id="cart-title">Shopping trolley <span>({totalItems})</span></h2></div><button className="close-button" onClick={onClose} aria-label="Close trolley"><X /></button></div>
        {cart.length === 0 ? <EmptyState icon={ShoppingCart} title="Your trolley is empty" body="Add recovered materials to prepare an order reservation." action={<button className="button button-orange" onClick={onClose}>Explore materials</button>} /> : <>
          <div className="cart-lines">{cart.map((line) => {
            const meta = categoryInfo(line.category);
            const max = availableCount(line.category);
            return <div className="cart-line" key={line.category}>
              <div className={`cart-line-icon ${meta.tone}`}><CategoryIcon icon={meta.icon} /></div>
              <div className="cart-line-info"><strong>Recovered {displayCategory(line.category)}</strong><span>Price on request · {max} available now</span>
                <div className="quantity-control compact"><button onClick={() => onChange(line.category, line.quantity - 1)} aria-label={`Remove one ${line.category}`}><Minus size={13} /></button><strong>{line.quantity}</strong><button onClick={() => onChange(line.category, line.quantity + 1)} disabled={line.quantity >= max} aria-label={`Add one ${line.category}`}><Plus size={13} /></button></div>
              </div>
              <button className="remove-line" aria-label={`Remove ${line.category}`} onClick={() => onChange(line.category, 0)}><X size={16} /></button>
            </div>;
          })}</div>
          <div className="cart-summary"><div><span>Items</span><strong>{totalItems}</strong></div><div><span>Order value</span><strong>Quote pending</strong></div><p>Placing your order reserves available items in the backend. Pricing, payment, and shipping are not configured.</p><button className="button button-orange button-wide" onClick={onCheckout} disabled={busy}>{busy ? <RefreshCw className="spin" size={16} /> : <LockKeyhole size={16} />} {busy ? 'Placing reservation…' : 'Place order reservation'}</button></div>
        </>}
      </aside>
    </div>
  );
}

function Marketplace({
  inventory,
  categories,
  search,
  selectedCategory,
  setSelectedCategory,
  onDetails,
  onAdd,
  onAdmin,
}: {
  inventory: InventoryItem[];
  categories: Category[];
  search: string;
  selectedCategory: string | null;
  setSelectedCategory: (category: string | null) => void;
  onDetails: (category: string) => void;
  onAdd: (category: string, quantity?: number) => void;
  onAdmin: () => void;
}) {
  const availableItems = inventory.filter((item) => item.availability === 'available');
  const categoryNames = MATERIAL_CATEGORIES.map((item) => item.name).filter((name) => categories.length === 0 || categories.some((category) => category.name === name));
  const counts = useMemo(() => Object.fromEntries(categoryNames.map((name) => [name, availableItems.filter((item) => item.category === name).length])), [availableItems, categoryNames]);
  const recent = [...availableItems].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)).slice(0, 4);
  const query = search.trim().toLowerCase();
  const filteredNames = categoryNames.filter((name) => {
    const matchesCategory = selectedCategory === null || name === selectedCategory;
    const aliases = name === 'Wires' ? 'wires and cables' : '';
    const matchesSearch = !query || `${name} ${displayCategory(name)} ${aliases} ${categoryInfo(name).eyebrow} ${categoryInfo(name).description}`.toLowerCase().includes(query);
    return matchesCategory && matchesSearch;
  });
  const popularNames = [...categoryNames].filter((name) => counts[name] > 0).sort((a, b) => counts[b] - counts[a]);
  const displayNames = selectedCategory || query ? filteredNames : popularNames;
  const totalAvailable = availableItems.length;
  return (
    <>
      <main className="marketplace-main">
        <section className="hero-section">
          <div className="hero-copy">
            <div className="hero-kicker"><span className="hero-kicker-dot" /> A more circular supply chain</div>
            <h1>Materials with<br /><em>a second life.</em></h1>
            <p>Discover recovered electronic materials and sorted e-waste inventory. Every available unit comes from a successful sorting record.</p>
            <div className="hero-actions"><button className="button button-orange button-large" onClick={() => document.getElementById('materials')?.scrollIntoView({ behavior: 'smooth' })}>Explore materials <ArrowRight size={18} /></button><button className="text-link light" onClick={onAdmin}>View operations <ArrowUpRight size={17} /></button></div>
            <div className="hero-proof"><span><ShieldCheck size={16} /> Recorded inventory</span><span><LockKeyhole size={15} /> Quote-based ordering</span></div>
          </div>
          <div className="hero-art">
            <img src="https://images.unsplash.com/photo-1518770660439-4636190af475?auto=format&fit=crop&w=1300&q=88" alt="Representative close-up image of a printed circuit board" />
            <div className="hero-photo-wash" />
            <div className="hero-art-card"><span className="art-card-icon"><Recycle size={19} /></span><span><strong>{totalAvailable.toLocaleString()} material units</strong><small>currently available in inventory</small></span><ArrowUpRight size={18} /></div>
            <div className="hero-orbit orbit-one" /><div className="hero-orbit orbit-two" />
          </div>
          <div className="hero-bottom"><span>RECOVERED <b>·</b> SORTED <b>·</b> READY TO REUSE</span><span>Browse by material type <ChevronDown size={15} /></span></div>
        </section>

        <section className="trust-strip" aria-label="Marketplace information">
          <div><span className="trust-icon"><PackageCheck size={21} /></span><span><strong>Inventory-backed</strong><small>Available stock comes from backend records</small></span></div>
          <div><span className="trust-icon"><BadgeCheck size={21} /></span><span><strong>Sorting record attached</strong><small>Items are traceable to a successful sort</small></span></div>
          <div><span className="trust-icon orange"><ArrowDownUp size={21} /></span><span><strong>Quote before purchase</strong><small>Price and shipping are arranged separately</small></span></div>
        </section>

        <section className="section-block category-section" id="materials">
          <div className="section-heading"><div><span className="eyebrow">SHOP MATERIALS</span><h2>Find your next input</h2><p>Explore recovered stock by material category.</p></div><button className="text-link" onClick={() => setSelectedCategory(null)}>View all categories <ArrowRight size={16} /></button></div>
          <div className="category-grid">{MATERIAL_CATEGORIES.map((category) => {
            const count = counts[category.name] ?? 0;
            return <button key={category.name} className={`category-tile ${category.tone} ${selectedCategory === category.name ? 'selected' : ''}`} onClick={() => { setSelectedCategory(selectedCategory === category.name ? null : category.name); document.getElementById('popular')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }}>
              <span className="category-tile-icon"><CategoryIcon icon={category.icon} size={23} /></span><span className="category-tile-copy"><strong>{displayCategory(category.name)}</strong><small>{count} {count === 1 ? 'unit' : 'units'} available</small></span><ChevronRight size={18} className="category-arrow" />
            </button>;
          })}</div>
        </section>

        <section className="section-block popular-section" id="popular">
          <div className="section-heading"><div><span className="eyebrow">MARKETPLACE INVENTORY</span><h2>{selectedCategory ? `Available ${displayCategory(selectedCategory)}` : query ? 'Search results' : 'Popular right now'}</h2><p>{selectedCategory || query ? 'Materials currently recorded as available.' : 'Categories with available recovered stock, ordered by current quantity.'}</p></div><button className="filter-button" onClick={() => setSelectedCategory(null)}><ListFilter size={16} /> All materials</button></div>
          {displayNames.length > 0 ? <div className="product-grid">{displayNames.map((name) => <MaterialCard key={name} category={name} stockCount={counts[name] ?? 0} onDetails={() => onDetails(name)} onAdd={() => onAdd(name)} />)}</div> : <EmptyState icon={Boxes} title={query ? 'No matching material category' : 'No available stock yet'} body={query ? 'Try another category or clear your search.' : 'Available materials will appear here when successful sorting records create inventory.'} action={selectedCategory || query ? <button className="button button-light" onClick={() => { setSelectedCategory(null); }}>Clear filters</button> : undefined} />}
        </section>

        <section className="recent-section section-block">
          <div className="section-heading"><div><span className="eyebrow">FRESHLY RECORDED</span><h2>Recently added materials</h2><p>The latest individual stock records from the inventory API.</p></div><span className="live-label"><span /> LIVE INVENTORY</span></div>
          {recent.length > 0 ? <div className="recent-grid">{recent.map((item) => <article key={item.item_id} className="recent-card"><MaterialImage category={item.category} className="recent-card-image" /><div className="recent-card-content"><span className="recent-category">{categoryInfo(item.category).eyebrow}</span><h3>Recovered {displayCategory(item.category)}</h3><p><Package size={14} /> Item {shortId(item.item_id)}</p><div className="recent-card-bottom"><StatusPill label="Available" tone="good" /><small>{formatDate(item.created_at)}</small></div></div></article>)}</div> : <div className="recent-empty"><Clock3 size={18} /><span>New inventory records will show here after a successful sort.</span></div>}
        </section>

        <section className="quote-cta"><div className="quote-cta-icon"><Sparkles size={23} /></div><div><span className="eyebrow">PRICING & SPECIFICATIONS</span><h2>Need a material quote?</h2><p>Current records don’t include price, grade, or shipping details. Review available stock, then arrange those details before purchase.</p></div><button className="button button-light" onClick={() => onDetails(popularNames[0] ?? 'PCBs')}>Review inventory <ArrowRight size={16} /></button></section>
      </main>
    </>
  );
}

function AdminDashboard({
  inventory,
  events,
  categories,
  edgeStatus,
  edgeError,
  backendOnline,
  onRefresh,
  onAvailability,
}: {
  inventory: InventoryItem[];
  events: SortingEvent[];
  categories: Category[];
  edgeStatus: EdgeAgentStatus | null;
  edgeError: string | null;
  backendOnline: boolean;
  onRefresh: () => void;
  onAvailability: (itemId: string, availability: InventoryAvailability) => Promise<void>;
}) {
  const [streamFailed, setStreamFailed] = useState(false);
  const [updating, setUpdating] = useState<string | null>(null);
  const [manageError, setManageError] = useState<string | null>(null);
  const available = inventory.filter((item) => item.availability === 'available').length;
  const reserved = inventory.filter((item) => item.availability === 'reserved').length;
  const sold = inventory.filter((item) => item.availability === 'sold').length;
  const successful = events.filter((event) => event.sorting_status === 'success').length;
  const needsReview = events.filter((event) => event.sorting_status === 'needs_review').length;
  const failed = events.filter((event) => event.sorting_status === 'failed').length;
  const categoryStats = MATERIAL_CATEGORIES.map((category) => ({
    name: category.name,
    label: displayCategory(category.name),
    count: events.filter((event) => event.category === category.name).length,
  }));
  const maxCategory = Math.max(1, ...categoryStats.map((item) => item.count));
  const ai = edgeStatus?.ai;
  const prediction = ai?.prediction;
  const simulated = edgeStatus?.machine.mode === 'simulation' || edgeStatus?.esp32.mode === 'simulation';
  const hardwareConnected = !simulated && edgeStatus?.esp32.mode === 'hardware' && edgeStatus.esp32.connected;
  const machineTone = simulated ? 'warn' : hardwareConnected ? 'good' : 'bad';
  const machineLabel = !edgeStatus ? 'Agent offline' : simulated ? 'Simulation mode' : hardwareConnected ? 'Online · status only' : 'Offline';
  const esp32Label = !edgeStatus ? 'Agent offline' : simulated ? 'Simulation · no hardware' : hardwareConnected ? edgeStatus.esp32.status : 'Disconnected';
  const cameraTone = !edgeStatus || !edgeStatus.camera.connected ? 'bad' : 'good';
  const aiTone = !ai?.available ? 'bad' : ai.prediction_needs_review ? 'warn' : 'good';
  const categoriesProvided = categories.filter((category) => category.name !== 'Others').length;

  const updateStatus = async (itemId: string, availability: InventoryAvailability) => {
    setUpdating(itemId); setManageError(null);
    try { await onAvailability(itemId, availability); }
    catch (error) { setManageError(error instanceof Error ? error.message : 'Could not update inventory.'); }
    finally { setUpdating(null); }
  };

  return (
    <main className="admin-main">
      <div className="admin-page-header"><div><span className="eyebrow">OPERATIONS CENTER</span><h1>Admin dashboard</h1><p>Inventory, sorting records, and local machine status from connected services.</p></div><button className="button button-light" onClick={onRefresh}><RefreshCw size={16} /> Refresh data</button></div>
      {!backendOnline && <div className="connection-banner error"><CircleAlert size={18} /><div><strong>Backend API is offline</strong><span>Start the FastAPI service at 127.0.0.1:8000 to load inventory, categories, and orders.</span></div></div>}
      {!edgeAgentConfigured && <div className="connection-banner error"><WifiOff size={18} /><div><strong>Local Edge Agent not connected</strong><span>Configure the Edge Agent URL to show camera, AI, and machine status.</span></div></div>}
      <section className="admin-status-grid">
        <div className="admin-status-card"><div className="status-card-top"><span className="admin-status-icon green"><Activity size={19} /></span><StatusPill label={machineLabel} tone={machineTone} /></div><small>Machine</small><strong>{simulated ? 'Simulation only' : edgeStatus?.machine.status ?? 'Unavailable'}</strong><span className="admin-card-note">Motion commands disabled in the frontend</span></div>
        <div className="admin-status-card"><div className="status-card-top"><span className="admin-status-icon orange"><Radio size={19} /></span><StatusPill label={esp32Label} tone={simulated ? 'warn' : hardwareConnected ? 'good' : 'bad'} /></div><small>ESP32 connection</small><strong>{simulated ? 'Mock / simulation' : hardwareConnected ? edgeStatus?.esp32.port ?? 'Serial port' : 'Disconnected'}</strong><span className="admin-card-note">{edgeStatus?.esp32.error ?? 'Status and sensor monitoring only'}</span></div>
        <div className="admin-status-card"><div className="status-card-top"><span className="admin-status-icon sage"><Wifi size={19} /></span><StatusPill label={edgeStatus?.camera.status ?? 'Agent offline'} tone={cameraTone} /></div><small>Camera</small><strong>{edgeStatus?.camera.connected ? 'Live feed active' : 'Waiting for Edge Agent'}</strong><span className="admin-card-note">Camera connection is managed by the Edge Agent</span></div>
        <div className="admin-status-card"><div className="status-card-top"><span className="admin-status-icon stone"><Sparkles size={19} /></span><StatusPill label={ai?.status ?? 'Agent offline'} tone={aiTone} /></div><small>AI classifier</small><strong>{prediction?.category ?? (ai?.available ? 'Waiting for a prediction' : 'Model unavailable')}</strong><span className="admin-card-note">{ai?.available ? 'Confidence is a model score, not accuracy' : ai?.error ?? 'Connect to the local Edge Agent'}</span></div>
      </section>

      <section className="admin-content-grid">
        <article className="panel camera-panel">
          <div className="panel-heading"><div><span className="eyebrow">EDGE AGENT FEED</span><h2>Live camera</h2></div><StatusPill label={edgeStatus?.camera.status ?? 'Unavailable'} tone={cameraTone} /></div>
          <div className="admin-camera-wrap">
            {api.edgeVideoUrl && edgeStatus?.camera.connected && !streamFailed ? <img src={api.edgeVideoUrl} alt="Live camera stream supplied by the local Edge Agent" onError={() => setStreamFailed(true)} /> : null}
            <div className="camera-placeholder"><span><WifiOff size={26} /></span><strong>{streamFailed ? 'Camera stream not available' : edgeStatus?.camera.connected ? 'Waiting for stream frames' : 'No live stream'}</strong><small>{edgeStatus?.camera.error ?? 'Connect the Android IP Webcam in the Edge Agent dashboard. This site does not connect directly to the phone.'}</small></div>
            {edgeStatus?.camera.connected && <span className="stream-badge"><i /> LIVE</span>}
          </div>
          <div className="camera-foot"><span><LockKeyhole size={14} /> Stream relayed through Edge Agent</span>{edgeAgentConfigured && <a href="http://127.0.0.1:8765" target="_blank" rel="noreferrer">Open local agent <ExternalLink size={13} /></a>}</div>
        </article>

        <article className="panel prediction-panel">
          <div className="panel-heading"><div><span className="eyebrow">CURRENT MODEL OUTPUT</span><h2>AI prediction</h2></div><Sparkles size={19} className="panel-heading-icon" /></div>
          {prediction ? <>
            <div className={`prediction-decision ${prediction.needs_review ? 'review' : 'accepted'}`}><span>{prediction.needs_review ? <CircleAlert size={18} /> : <CircleCheck size={18} />}</span><div><strong>{prediction.needs_review ? 'Needs manual review' : 'Candidate accepted'}</strong><small>Experimental classifier · not machine accuracy</small></div></div>
            <div className="prediction-result"><span>Predicted category</span><strong>{displayCategory(prediction.category)}</strong></div>
            <div className="prediction-result"><span>Candidate category</span><strong>{displayCategory(prediction.candidate_category)}</strong></div>
            <div className="confidence-row"><div><span>Confidence score</span><strong>{(prediction.confidence * 100).toFixed(1)}%</strong></div><div><span>Review threshold</span><strong>{(prediction.confidence_threshold * 100).toFixed(1)}%</strong></div></div>
            <div className="confidence-track"><span style={{ width: `${Math.min(100, Math.max(0, prediction.confidence * 100))}%` }} /></div>
            <p className="prediction-footnote">Confidence is a model score, not accuracy. No prediction is sent to hardware automatically.</p>
          </> : <EmptyState icon={Sparkles} title={ai?.available ? 'Waiting for a camera prediction' : 'Classifier unavailable'} body={ai?.error ?? 'Start the Edge Agent and connect its camera to see prediction details.'} />}
          <div className="sensors-summary"><strong>{simulated ? 'Simulated sensor state' : 'ESP32 sensor state'}</strong><span>{edgeStatus?.esp32.sensors ? Object.entries(edgeStatus.esp32.sensors).map(([name, active]) => `${name}: ${active === null ? '—' : active ? 'active' : 'clear'}`).join(' · ') : 'No sensor data'}</span></div>
          {edgeError && <p className="inline-error">{edgeError}</p>}
        </article>
      </section>

      <section className="admin-stats-row">
        <div className="panel stat-overview"><div className="panel-heading"><div><span className="eyebrow">SORTING OVERVIEW</span><h2>Recent activity</h2></div><span className="muted-caption">Last {events.length} records</span></div>
          <div className="stats-mini-grid"><div><span>Sorting events</span><strong>{events.length}</strong></div><div><span>Successful</span><strong>{successful}</strong></div><div><span>Needs review</span><strong>{needsReview}</strong></div><div><span>Failed</span><strong>{failed}</strong></div></div>
          <div className="category-bars">{categoryStats.map((item) => <div className="category-bar-row" key={item.name}><span>{item.label}</span><div className="bar-track"><span style={{ width: `${(item.count / maxCategory) * 100}%` }} /></div><strong>{item.count}</strong></div>)}</div>
        </div>
        <div className="panel inventory-overview"><div className="panel-heading"><div><span className="eyebrow">STOCK STATUS</span><h2>Inventory snapshot</h2></div><Boxes size={20} className="panel-heading-icon" /></div>
          <div className="inventory-total"><strong>{inventory.length}</strong><span>recorded inventory units</span></div>
          <div className="inventory-status-line"><span><i className="status-color available" />Available</span><strong>{available}</strong></div>
          <div className="inventory-status-line"><span><i className="status-color reserved" />Reserved</span><strong>{reserved}</strong></div>
          <div className="inventory-status-line"><span><i className="status-color sold" />Sold</span><strong>{sold}</strong></div>
          <div className="category-count-note">{categoriesProvided} marketplace categories loaded from backend</div>
        </div>
      </section>

      <section className="panel history-panel">
        <div className="panel-heading"><div><span className="eyebrow">SORTING EVENTS API</span><h2>Sorting history</h2><p>Most recent events recorded by the backend.</p></div><Clock3 size={20} className="panel-heading-icon" /></div>
        {events.length ? <div className="table-scroll"><table><thead><tr><th>Item ID</th><th>Category</th><th>AI score</th><th>Status</th><th>Recorded</th></tr></thead><tbody>{events.slice(0, 10).map((event) => <tr key={event.item_id}><td className="mono">{shortId(event.item_id)}</td><td>{displayCategory(event.category)}</td><td>{(event.ai_confidence * 100).toFixed(1)}%</td><td><StatusPill label={event.sorting_status.replace('_', ' ')} tone={event.sorting_status === 'success' ? 'good' : event.sorting_status === 'needs_review' ? 'warn' : 'bad'} /></td><td>{formatDate(event.timestamp)}</td></tr>)}</tbody></table></div> : <EmptyState icon={Clock3} title="No sorting records yet" body="Events will appear after the Edge Agent submits a manually reviewed record." />}
      </section>

      <section className="panel listing-panel">
        <div className="panel-heading"><div><span className="eyebrow">CATALOG MANAGEMENT</span><h2>Inventory listings</h2><p>Manage availability using the backend's inventory status field.</p></div><StatusPill label="Backend inventory" tone={backendOnline ? 'good' : 'bad'} /></div>
        <div className="listing-explainer"><CircleAlert size={17} /><span>Price, item grade, descriptions, and listing creation are not supported by the current backend. Listings below show only real sorted inventory records.</span></div>
        {manageError && <p className="inline-error">{manageError}</p>}
        {inventory.length ? <div className="table-scroll"><table><thead><tr><th>Inventory item</th><th>Category</th><th>Sort record</th><th>Added</th><th>Availability</th><th>Update</th></tr></thead><tbody>{inventory.slice(0, 30).map((item) => <InventoryManageRow key={item.item_id} item={item} busy={updating === item.item_id} onSave={updateStatus} />)}</tbody></table></div> : <EmptyState icon={Package} title="No inventory to manage" body="Successful sorting events create individual inventory records." />}
        {inventory.length > 30 && <p className="table-footnote">Showing 30 of {inventory.length} inventory records.</p>}
      </section>
    </main>
  );
}

function InventoryManageRow({ item, busy, onSave }: { item: InventoryItem; busy: boolean; onSave: (itemId: string, availability: InventoryAvailability) => Promise<void> }) {
  const [value, setValue] = useState(item.availability);
  useEffect(() => setValue(item.availability), [item.availability]);
  return <tr><td className="mono">{shortId(item.item_id)}</td><td>{displayCategory(item.category)}</td><td><span className="status-pill good"><span className="status-dot" />{item.sorting_status}</span></td><td>{formatDate(item.created_at)}</td><td><select className="availability-select" aria-label={`Availability for ${shortId(item.item_id)}`} value={value} onChange={(event) => setValue(event.target.value as InventoryAvailability)}><option value="available">Available</option><option value="reserved">Reserved</option><option value="sold">Sold</option></select></td><td><button className="save-status-button" disabled={busy || value === item.availability} onClick={() => void onSave(item.item_id, value)}>{busy ? <RefreshCw className="spin" size={14} /> : <Check size={15} />} Save</button></td></tr>;
}

function OrdersPage({ orders, inventory, onShop }: { orders: Order[]; inventory: InventoryItem[]; onShop: () => void }) {
  const categoryByItem = useMemo(() => new Map(inventory.map((item) => [item.item_id, item.category])), [inventory]);
  const [query, setQuery] = useState('');
  const filtered = orders.filter((order) => `${order.order_id} ${order.item_id} ${displayCategory(categoryByItem.get(order.item_id) ?? '')} ${order.status}`.toLowerCase().includes(query.trim().toLowerCase()));
  return <main className="orders-main">
    <div className="admin-page-header"><div><span className="eyebrow">YOUR ACCOUNT</span><h1>Order history</h1><p>Orders returned by the existing backend API.</p></div><button className="button button-orange" onClick={onShop}>Continue shopping <ArrowRight size={16} /></button></div>
    <section className="panel orders-panel">
      <div className="order-toolbar"><div><h2>Reservations & orders</h2><span>{orders.length} records</span></div><label className="table-search"><Search size={16} /><input placeholder="Search order history" value={query} onChange={(event) => setQuery(event.target.value)} /></label></div>
      <div className="order-notice"><LockKeyhole size={16} /><span>Orders reserve inventory in the backend. Payment, fulfilment, cancellation, and shipping workflows are not available in this system.</span></div>
      {filtered.length ? <div className="table-scroll"><table><thead><tr><th>Order ID</th><th>Material</th><th>Item</th><th>Status</th><th>Placed</th></tr></thead><tbody>{filtered.map((order) => <tr key={order.order_id}><td className="mono">{shortId(order.order_id)}</td><td>{displayCategory(categoryByItem.get(order.item_id) ?? 'Recovered material')}</td><td className="mono">{shortId(order.item_id)}</td><td><StatusPill label={order.status} tone={order.status === 'placed' ? 'good' : order.status === 'cancelled' ? 'bad' : 'neutral'} /></td><td>{formatDate(order.created_at)}</td></tr>)}</tbody></table></div> : <EmptyState icon={PackageCheck} title={query ? 'No matching orders' : 'No orders yet'} body={query ? 'Try another search term.' : 'When you place an order reservation, the backend order record will appear here.'} action={!query ? <button className="button button-orange" onClick={onShop}>Browse materials <ArrowRight size={16} /></button> : undefined} />}
    </section>
  </main>;
}

function Footer({ onAdmin }: { onAdmin: () => void }) {
  return <footer className="site-footer"><div className="footer-inner"><div className="footer-brand"><span className="brand-mark"><Recycle size={23} /></span><div><strong>reloop</strong><small>materials marketplace</small></div></div><p>A clearer route for recovered electronic materials.</p><div className="footer-links"><button onClick={onAdmin}>Operations</button><span>Prices and grades are not included in current inventory records.</span></div></div><div className="footer-bottom"><span>© {new Date().getFullYear()} ReLoop Marketplace</span><span>Built around verified backend inventory</span></div></footer>;
}

function App() {
  const [view, setView] = useState<ViewName>('marketplace');
  const [categories, setCategories] = useState<Category[]>([]);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [events, setEvents] = useState<SortingEvent[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [cart, setCart] = useState<CartLine[]>(readSavedCart);
  const [search, setSearch] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [detailCategory, setDetailCategory] = useState<string | null>(null);
  const [cartOpen, setCartOpen] = useState(false);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [backendOnline, setBackendOnline] = useState(false);
  const [edgeStatus, setEdgeStatus] = useState<EdgeAgentStatus | null>(null);
  const [edgeError, setEdgeError] = useState<string | null>(null);
  const edgeEndpointMissing = useRef(false);
  const [placingOrder, setPlacingOrder] = useState(false);

  const refreshBackend = useCallback(async (showLoading = false) => {
    if (showLoading) setRefreshing(true);
    const results = await Promise.allSettled([api.health(), api.categories(), api.inventory(), api.sortingEvents(), api.orders()]);
    const [health, categoryResult, inventoryResult, eventResult, orderResult] = results;
    if (health.status === 'fulfilled') setBackendOnline(health.value.status === 'ok' && health.value.database === 'ok');
    else setBackendOnline(false);
    if (categoryResult.status === 'fulfilled') setCategories(categoryResult.value);
    if (inventoryResult.status === 'fulfilled') setInventory(inventoryResult.value);
    if (eventResult.status === 'fulfilled') setEvents(eventResult.value);
    if (orderResult.status === 'fulfilled') setOrders(orderResult.value);
    const firstError = results.find((result) => result.status === 'rejected');
    if (firstError?.status === 'rejected') setBackendError(firstError.reason instanceof Error ? firstError.reason.message : 'Backend API could not be reached.');
    else setBackendError(null);
    setLoading(false);
    setRefreshing(false);
  }, []);

  const refreshEdge = useCallback(async (retry = false) => {
    if (!edgeAgentConfigured || (edgeEndpointMissing.current && !retry)) return;
    edgeEndpointMissing.current = false;
    try {
      const status = await api.edgeStatus();
      setEdgeStatus(status);
      setEdgeError(null);
    } catch (error) {
      edgeEndpointMissing.current = error instanceof ApiError && error.status === 404;
      setEdgeError(error instanceof Error ? error.message : 'Edge Agent is unavailable.');
      setEdgeStatus(null);
    }
  }, []);

  useEffect(() => { void refreshBackend(); void refreshEdge(); }, [refreshBackend, refreshEdge]);
  useEffect(() => {
    const timer = window.setInterval(() => { void refreshBackend(); }, 15000);
    return () => window.clearInterval(timer);
  }, [refreshBackend]);
  useEffect(() => {
    if (view !== 'admin' || !edgeAgentConfigured) return;
    void refreshEdge();
    const timer = window.setInterval(() => { void refreshEdge(); }, 2500);
    return () => window.clearInterval(timer);
  }, [view, refreshEdge]);
  useEffect(() => { localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(cart)); }, [cart]);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 4200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const availableItems = useMemo(() => inventory.filter((item) => item.availability === 'available'), [inventory]);
  const cartCount = cart.reduce((sum, line) => sum + line.quantity, 0);
  const detailItems = detailCategory ? inventory.filter((item) => item.category === detailCategory) : [];

  const openDetails = (category: string) => setDetailCategory(category);
  const addToCart = (category: string, quantity = 1) => {
    const available = availableItems.filter((item) => item.category === category).length;
    if (available < 1) {
      setToast({ text: 'No stock is currently available in this category.', tone: 'error' });
      return;
    }
    setCart((current) => {
      const line = current.find((item) => item.category === category);
      const nextQuantity = Math.min(available, (line?.quantity ?? 0) + quantity);
      return line ? current.map((item) => item.category === category ? { ...item, quantity: nextQuantity } : item) : [...current, { category, quantity: Math.min(available, quantity) }];
    });
    setToast({ text: `${Math.min(available, quantity)} ${displayCategory(category)} ${quantity === 1 ? 'unit' : 'units'} added to your trolley.`, tone: 'success' });
  };

  const updateCartQuantity = (category: string, quantity: number) => {
    const available = availableItems.filter((item) => item.category === category).length;
    if (quantity <= 0) setCart((current) => current.filter((item) => item.category !== category));
    else setCart((current) => current.map((item) => item.category === category ? { ...item, quantity: Math.min(quantity, available) } : item).filter((item) => item.quantity > 0));
  };

  const placeOrder = async () => {
    if (!cart.length || placingOrder) return;
    setPlacingOrder(true);
    let placedCount = 0;
    let failedMessage: string | null = null;
    const consumedIds = new Set<string>();
    for (const line of cart) {
      const choices = availableItems.filter((item) => item.category === line.category && !consumedIds.has(item.item_id)).slice(0, line.quantity);
      if (choices.length < line.quantity) {
        failedMessage = `Only ${choices.length} ${line.category} unit(s) remain available. Refresh and review your trolley.`;
        break;
      }
      for (const item of choices) {
        try {
          await api.placeOrder(item.item_id);
          consumedIds.add(item.item_id);
          placedCount += 1;
        } catch (error) {
          failedMessage = error instanceof Error ? error.message : 'Order placement failed.';
          break;
        }
      }
      if (failedMessage) break;
    }
    if (placedCount) {
      const placedByCategory = new Map<string, number>();
      for (const id of consumedIds) {
        const item = availableItems.find((candidate) => candidate.item_id === id);
        if (item) placedByCategory.set(item.category, (placedByCategory.get(item.category) ?? 0) + 1);
      }
      setCart((current) => current.map((line) => ({ ...line, quantity: line.quantity - (placedByCategory.get(line.category) ?? 0) })).filter((line) => line.quantity > 0));
      await refreshBackend();
      setToast({ text: failedMessage ? `${placedCount} item(s) reserved. ${failedMessage}` : `${placedCount} item(s) reserved. Pricing and payment are handled separately.`, tone: failedMessage ? 'info' : 'success' });
      if (!failedMessage) setCartOpen(false);
      setView('orders');
    } else if (failedMessage) {
      setToast({ text: failedMessage, tone: 'error' });
      await refreshBackend();
    }
    setPlacingOrder(false);
  };

  const updateAvailability = async (itemId: string, availability: InventoryAvailability) => {
    const updated = await api.updateInventory(itemId, availability);
    setInventory((current) => current.map((item) => item.item_id === itemId ? updated : item));
    setToast({ text: `Inventory ${shortId(itemId)} updated to ${availability}.`, tone: 'success' });
  };

  const handleSearch = (event: FormEvent) => {
    event.preventDefault();
    setView('marketplace');
    setSelectedCategory(null);
    document.getElementById('popular')?.scrollIntoView({ behavior: 'smooth' });
  };

  return <div className="app-shell">
    <Header view={view} setView={setView} search={search} setSearch={setSearch} cartCount={cartCount} openCart={() => setCartOpen(true)} onSearch={handleSearch} />
    {view === 'marketplace' && <Marketplace inventory={inventory} categories={categories} search={search} selectedCategory={selectedCategory} setSelectedCategory={setSelectedCategory} onDetails={openDetails} onAdd={addToCart} onAdmin={() => setView('admin')} />}
    {view === 'admin' && <AdminDashboard inventory={inventory} events={events} categories={categories} edgeStatus={edgeStatus} edgeError={edgeError} backendOnline={backendOnline} onRefresh={() => { void refreshBackend(true); void refreshEdge(true); }} onAvailability={updateAvailability} />}
    {view === 'orders' && <OrdersPage orders={orders} inventory={inventory} onShop={() => setView('marketplace')} />}
    <Footer onAdmin={() => setView('admin')} />

    {detailCategory && <ProductDetailsDialog category={detailCategory} items={detailItems} onClose={() => setDetailCategory(null)} onAdd={(quantity) => { addToCart(detailCategory, quantity); setDetailCategory(null); }} />}
    {cartOpen && <CartDrawer cart={cart} inventory={inventory} onChange={updateCartQuantity} onClose={() => setCartOpen(false)} onCheckout={() => void placeOrder()} busy={placingOrder} />}
    {toast && <div className={`toast ${toast.tone}`} role="status"><span>{toast.tone === 'success' ? <CircleCheck size={18} /> : toast.tone === 'error' ? <CircleAlert size={18} /> : <Activity size={18} />}</span>{toast.text}<button onClick={() => setToast(null)} aria-label="Dismiss notification"><X size={16} /></button></div>}
    {loading && <div className="loading-banner"><RefreshCw className="spin" size={14} /> Connecting to the inventory backend…</div>}
    {backendError && !loading && <div className="backend-status-banner"><CircleAlert size={15} /> Backend unavailable · {backendError}<button onClick={() => void refreshBackend(true)}>Retry</button></div>}
    {refreshing && <span className="refresh-indicator" aria-label="Refreshing data"><RefreshCw className="spin" size={14} /></span>}
  </div>;
}

export default App;
