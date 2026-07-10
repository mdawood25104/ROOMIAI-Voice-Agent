'use client';

import { useEffect, useState, useCallback, useRef } from 'react';
import { motion, AnimatePresence, animate, useInView } from 'motion/react';
import {
  Building2,
  BookOpen,
  CheckCircle2,
  PencilLine,
  XCircle,
  RefreshCw,
  User,
  Mail,
  Phone,
  Calendar,
  ArrowRight,
  Hash,
  Coffee,
  Shirt,
  PawPrint,
  Sparkles,
  ClipboardList,
  Search,
} from 'lucide-react';

interface BookingService {
  name: string;
  code: string;
  line_total: number;
}

interface Booking {
  id: number;
  confirmation_number: string;
  guest_name: string;
  email: string;
  phone: string;
  check_in: string;
  check_out: string;
  nights: number;
  num_guests: number;
  rate_per_night: number;
  room_total: number;
  services_total: number;
  taxes: number;
  grand_total: number;
  status: string;
  cancellation_reference: string | null;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string | null;
  room_type_name: string;
  room_type_code: string;
  services: BookingService[];
}

type TabKey = 'confirmed' | 'modified' | 'cancelled';

// =============================================================
// Helpers
// =============================================================
const formatDate = (d: string) => {
  if (!d) return '—';
  try {
    return new Date(d).toLocaleDateString('en-US', {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  } catch {
    return d;
  }
};

const formatTime = (d: string) => {
  if (!d) return '';
  try {
    return new Date(d).toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return '';
  }
};

const serviceIconFor = (code: string) => {
  const c = (code || '').toUpperCase();
  if (c === 'BREAKFAST') return Coffee;
  if (c === 'LAUNDRY') return Shirt;
  if (c === 'PET') return PawPrint;
  return Sparkles;
};

// =============================================================
// Animated count-up number
// =============================================================
function AnimatedCounter({ value, color }: { value: number; color: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });

  useEffect(() => {
    if (!inView || !ref.current) return;
    const node = ref.current;
    const controls = animate(0, value, {
      duration: 1.1,
      ease: [0.16, 1, 0.3, 1],
      onUpdate(latest) {
        node.textContent = Math.round(latest).toString();
      },
    });
    return () => controls.stop();
  }, [inView, value]);

  return (
    <span ref={ref} style={{ ...styles.statNumber, color }}>
      0
    </span>
  );
}

// =============================================================
// Skeleton card (loading state)
// =============================================================
function SkeletonCard({ index }: { index: number }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay: index * 0.05 }}
      style={styles.card}
    >
      <div style={{ ...styles.cardHeader, gap: 12 }}>
        <div style={skel(160, 16)} />
        <div style={skel(80, 14)} />
      </div>
      <div style={{ padding: '16px 22px' }}>
        <div style={skel('60%', 14)} />
        <div style={{ height: 8 }} />
        <div style={skel('40%', 12)} />
      </div>
      <div style={{ padding: '16px 22px', display: 'flex', gap: 12 }}>
        <div style={skel('45%', 38)} />
        <div style={skel('45%', 38)} />
      </div>
      <div
        style={{
          padding: '16px 22px',
          display: 'grid',
          gridTemplateColumns: 'repeat(4, 1fr)',
          gap: 12,
        }}
      >
        {[0, 1, 2, 3].map((i) => (
          <div key={i} style={skel('100%', 32)} />
        ))}
      </div>
    </motion.div>
  );
}

function skel(width: number | string, height: number) {
  return {
    width,
    height,
    borderRadius: 8,
    background:
      'linear-gradient(90deg, rgba(148,163,184,0.12) 0%, rgba(148,163,184,0.22) 50%, rgba(148,163,184,0.12) 100%)',
    backgroundSize: '200% 100%',
    animation: 'shimmer 1.4s ease-in-out infinite',
  } as React.CSSProperties;
}

// =============================================================
// Page
// =============================================================
export default function DashboardPage() {
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState<TabKey>('confirmed');
  const [search, setSearch] = useState('');
  const [lastRefresh, setLastRefresh] = useState<Date>(new Date());

  const fetchBookings = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch('/api/bookings', { cache: 'no-store' });
      const data = await res.json();
      if (data.bookings) {
        setBookings(data.bookings);
      } else {
        setError(data.error || 'Failed to load bookings');
      }
    } catch {
      setError('Network error — could not reach server');
    } finally {
      setLoading(false);
      setLastRefresh(new Date());
    }
  }, []);

  useEffect(() => {
    fetchBookings();
  }, [fetchBookings]);

  const confirmed = bookings.filter(
    (b) => b.status === 'confirmed' && (!b.updated_at || b.updated_at === b.created_at)
  );
  const modified = bookings.filter(
    (b) => b.status !== 'cancelled' && b.updated_at && b.updated_at !== b.created_at
  );
  const cancelled = bookings.filter((b) => b.status === 'cancelled');

  const tabs: {
    key: TabKey;
    label: string;
    count: number;
    color: string;
    Icon: typeof CheckCircle2;
  }[] = [
      { key: 'confirmed', label: 'Confirmed', count: confirmed.length, color: '#22c55e', Icon: CheckCircle2 },
      { key: 'modified', label: 'Modified', count: modified.length, color: '#3b82f6', Icon: PencilLine },
      { key: 'cancelled', label: 'Cancelled', count: cancelled.length, color: '#ef4444', Icon: XCircle },
    ];

  const baseList =
    activeTab === 'confirmed' ? confirmed : activeTab === 'modified' ? modified : cancelled;

  const q = search.trim().toLowerCase();
  const currentBookings = q
    ? baseList.filter(
      (b) =>
        b.guest_name?.toLowerCase().includes(q) ||
        b.email?.toLowerCase().includes(q) ||
        b.confirmation_number?.toLowerCase().includes(q) ||
        b.phone?.toLowerCase().includes(q)
    )
    : baseList;

  return (
    <div style={styles.page}>
      <KeyframeStyles />

      {/* ========== Header ========== */}
      <motion.header
        style={styles.header}
        initial={{ opacity: 0, y: -8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
      >
        <div style={styles.headerContent}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <motion.div
              style={styles.logoBadge}
              initial={{ scale: 0.85, rotate: -8 }}
              animate={{ scale: 1, rotate: 0 }}
              transition={{ type: 'spring', stiffness: 220, damping: 18 }}
            >
              <Building2 size={22} color="#3b82f6" strokeWidth={2.4} />
            </motion.div>
            <div>
              <h1 style={styles.title}>
                <span style={styles.titleGradient}>RoomiAI</span>
                <span style={styles.titleBadge}>Management Dashboard</span>
              </h1>
              <p style={styles.subtitle}>Reservation Control Center</p>
            </div>
          </div>

          <div style={styles.headerRight}>
            <div style={styles.searchWrap}>
              <Search size={14} color="#94a3b8" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search guest, email, ROOMI-#"
                style={styles.searchInput}
              />
            </div>

            <div style={styles.refreshInfo}>
              <span style={styles.refreshLabel}>Last updated</span>
              <span style={styles.refreshTime}>
                {lastRefresh.toLocaleTimeString('en-US', {
                  hour: '2-digit',
                  minute: '2-digit',
                  second: '2-digit',
                })}
              </span>
            </div>

            <motion.button
              onClick={fetchBookings}
              disabled={loading}
              whileHover={{ scale: 1.04 }}
              whileTap={{ scale: 0.97 }}
              style={styles.refreshBtn}
            >
              <motion.span
                animate={loading ? { rotate: 360 } : { rotate: 0 }}
                transition={loading ? { duration: 0.9, repeat: Infinity, ease: 'linear' } : { duration: 0 }}
                style={{ display: 'inline-flex' }}
              >
                <RefreshCw size={14} />
              </motion.span>
              {loading ? 'Loading' : 'Refresh'}
            </motion.button>
          </div>
        </div>
      </motion.header>

      {/* ========== Stats ========== */}
      <div style={styles.statsRow}>
        {[
          { label: 'Total Bookings', value: bookings.length, color: '#e8a72c', Icon: BookOpen, accent: 'rgba(232,167,44,0.12)' },
          { label: 'Confirmed', value: confirmed.length, color: '#22c55e', Icon: CheckCircle2, accent: 'rgba(34,197,94,0.12)' },
          { label: 'Modified', value: modified.length, color: '#3b82f6', Icon: PencilLine, accent: 'rgba(59,130,246,0.12)' },
          { label: 'Cancelled', value: cancelled.length, color: '#ef4444', Icon: XCircle, accent: 'rgba(239,68,68,0.12)' },
        ].map((s, i) => (
          <motion.div
            key={s.label}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.05 * i }}
            whileHover={{ y: -3, boxShadow: '0 14px 40px rgba(15,23,42,0.08)' }}
            style={styles.statCard}
          >
            <div style={{ ...styles.statIconWrap, background: s.accent, color: s.color }}>
              <s.Icon size={18} strokeWidth={2.2} />
            </div>
            <AnimatedCounter value={s.value} color={s.color} />
            <span style={styles.statLabel}>{s.label}</span>
          </motion.div>
        ))}
      </div>

      {/* ========== Tabs ========== */}
      <div style={styles.tabContainer}>
        {tabs.map((tab) => {
          const isActive = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              style={{
                ...styles.tab,
                color: isActive ? tab.color : '#64748b',
              }}
            >
              <tab.Icon size={15} strokeWidth={2.2} />
              {tab.label}
              <span
                style={{
                  ...styles.tabCount,
                  background: isActive ? tab.color : 'rgba(148,163,184,0.25)',
                  color: isActive ? '#fff' : '#475569',
                }}
              >
                {tab.count}
              </span>
              {isActive && (
                <motion.div
                  layoutId="tab-underline"
                  style={{ ...styles.tabUnderline, background: tab.color }}
                  transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                />
              )}
            </button>
          );
        })}
      </div>

      {/* ========== Content ========== */}
      <div style={styles.content}>
        {error && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            style={styles.errorBox}
          >
            {error}
          </motion.div>
        )}

        {loading ? (
          <div style={styles.grid}>
            {[0, 1, 2, 3].map((i) => (
              <SkeletonCard key={i} index={i} />
            ))}
          </div>
        ) : currentBookings.length === 0 ? (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            style={styles.emptyState}
          >
            <div style={styles.emptyIconWrap}>
              <ClipboardList size={36} color="#94a3b8" strokeWidth={1.6} />
            </div>
            <p style={{ marginTop: 14, fontWeight: 600, color: '#475569' }}>
              {q
                ? `No matches for "${search}"`
                : `No ${activeTab} bookings yet`}
            </p>
            <p style={{ fontSize: 13, color: '#94a3b8', marginTop: 4 }}>
              {q ? 'Try a different keyword.' : 'New reservations will appear here in real time.'}
            </p>
          </motion.div>
        ) : (
          <AnimatePresence mode="popLayout">
            <motion.div key={activeTab} style={styles.grid} layout>
              {currentBookings.map((booking, idx) => (
                <BookingCard key={booking.id} booking={booking} index={idx} />
              ))}
            </motion.div>
          </AnimatePresence>
        )}
      </div>
    </div>
  );
}

// =============================================================
// Booking card
// =============================================================
function BookingCard({ booking, index }: { booking: Booking; index: number }) {
  const isCancelled = booking.status === 'cancelled';
  const isConfirmed = booking.status === 'confirmed' && !isCancelled;

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.4, delay: Math.min(index * 0.04, 0.4) }}
      whileHover={{ y: -4, boxShadow: '0 18px 48px rgba(15,23,42,0.1)' }}
      style={styles.card}
    >
      {/* Header */}
      <div style={styles.cardHeader}>
        <div>
          <span style={styles.cardConfirmation}>
            <Hash size={12} style={{ marginRight: 2, opacity: 0.7 }} />
            {booking.confirmation_number}
          </span>
          <span
            style={{
              ...styles.statusBadge,
              background: isConfirmed
                ? 'rgba(34,197,94,0.14)'
                : isCancelled
                  ? 'rgba(239,68,68,0.14)'
                  : 'rgba(59,130,246,0.14)',
              color: isConfirmed ? '#16a34a' : isCancelled ? '#dc2626' : '#2563eb',
              borderColor: isConfirmed
                ? 'rgba(34,197,94,0.32)'
                : isCancelled
                  ? 'rgba(239,68,68,0.32)'
                  : 'rgba(59,130,246,0.32)',
            }}
          >
            {isConfirmed && <span style={{ ...styles.pulseDot, background: '#22c55e' }} />}
            {booking.status.toUpperCase()}
          </span>
        </div>
        <div style={styles.roomBlock}>
          <span style={styles.roomName}>{booking.room_type_name}</span>
          <span style={styles.roomCode}>{booking.room_type_code}</span>
        </div>
      </div>

      {/* Guest */}
      <div style={styles.guestRow}>
        <span style={styles.guestName}>
          <User size={13} style={{ marginRight: 6, color: '#64748b' }} />
          {booking.guest_name}
        </span>
        {booking.email && (
          <span style={styles.guestMeta}>
            <Mail size={12} /> {booking.email}
          </span>
        )}
        {booking.phone && (
          <span style={styles.guestMeta}>
            <Phone size={12} /> {booking.phone}
          </span>
        )}
      </div>

      {/* Dates */}
      <div style={styles.datesRow}>
        <div style={styles.dateBlock}>
          <span style={styles.dateLabel}>
            <Calendar size={10} /> CHECK-IN
          </span>
          <span style={styles.dateValue}>{formatDate(booking.check_in)}</span>
        </div>
        <ArrowRight size={16} color="#cbd5e1" />
        <div style={styles.dateBlock}>
          <span style={styles.dateLabel}>
            <Calendar size={10} /> CHECK-OUT
          </span>
          <span style={styles.dateValue}>{formatDate(booking.check_out)}</span>
        </div>
        <div style={styles.nightsBadge}>{booking.nights}N</div>
      </div>

      {/* Services chips */}
      {booking.services && booking.services.length > 0 && (
        <div style={styles.servicesRow}>
          <span style={styles.servicesLabel}>
            <Sparkles size={11} /> ADD-ONS
          </span>
          <div style={styles.serviceChips}>
            {booking.services.map((s, i) => {
              const Icon = serviceIconFor(s.code);
              return (
                <motion.span
                  key={i}
                  initial={{ opacity: 0, scale: 0.85 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 0.1 + i * 0.05 }}
                  style={styles.serviceChip}
                  title={`$${s.line_total.toFixed(2)}`}
                >
                  <Icon size={11} />
                  {s.name}
                  <span style={styles.serviceChipPrice}>${s.line_total.toFixed(0)}</span>
                </motion.span>
              );
            })}
          </div>
        </div>
      )}

      {/* Pricing */}
      <div style={styles.pricingRow}>
        <PriceCell label="Rate" value={`$${Number(booking.rate_per_night || 0).toFixed(0)}/n`} />
        <PriceCell label="Room" value={`$${Number(booking.room_total || 0).toFixed(2)}`} />
        {booking.services_total > 0 ? (
          <PriceCell
            label="Add-ons"
            value={`$${Number(booking.services_total || 0).toFixed(2)}`}
            accent="#a855f7"
          />
        ) : (
          <PriceCell label="Tax" value={`$${Number(booking.taxes || 0).toFixed(2)}`} />
        )}
        <div style={{ ...styles.priceItem, ...styles.totalItem }}>
          <span style={styles.priceLabel}>Total</span>
          <span style={styles.totalValue}>${Number(booking.grand_total || 0).toFixed(2)}</span>
        </div>
      </div>

      {/* Cancellation info */}
      {isCancelled && booking.cancellation_reference && (
        <div style={styles.cancelInfo}>
          <XCircle size={12} style={{ marginRight: 6 }} />
          Ref: {booking.cancellation_reference}
          {booking.cancelled_at && ` • ${formatDate(booking.cancelled_at)} ${formatTime(booking.cancelled_at)}`}
        </div>
      )}

      {/* Footer */}
      <div style={styles.cardFooter}>
        <span>Booked {formatDate(booking.created_at)}</span>
        {booking.updated_at && booking.updated_at !== booking.created_at && (
          <span>Updated {formatDate(booking.updated_at)}</span>
        )}
      </div>
    </motion.div>
  );
}

function PriceCell({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div style={styles.priceItem}>
      <span style={styles.priceLabel}>{label}</span>
      <span style={{ ...styles.priceValue, color: accent || '#475569' }}>{value}</span>
    </div>
  );
}

// =============================================================
// Global keyframes (shimmer + spin)
// =============================================================
function KeyframeStyles() {
  return (
    <style jsx global>{`
      @keyframes shimmer {
        0% {
          background-position: -200% 0;
        }
        100% {
          background-position: 200% 0;
        }
      }
      @keyframes pulse-ring {
        0% {
          box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.5);
        }
        70% {
          box-shadow: 0 0 0 6px rgba(34, 197, 94, 0);
        }
        100% {
          box-shadow: 0 0 0 0 rgba(34, 197, 94, 0);
        }
      }
      input::placeholder {
        color: #94a3b8;
      }
    `}</style>
  );
}

// =============================================================
// Styles (light theme + glass-morphism)
// =============================================================
const styles: Record<string, React.CSSProperties> = {
  page: {
    minHeight: '100vh',
    background: `
      radial-gradient(circle at 18% 24%, rgba(59, 130, 246, 0.10) 0%, transparent 45%),
      radial-gradient(circle at 82% 70%, rgba(168, 85, 247, 0.10) 0%, transparent 45%),
      linear-gradient(135deg, #f8fafc 0%, #f1f5f9 50%, #ecf0f5 100%)
    `,
    color: '#1e293b',
    fontFamily: "'Inter', 'Segoe UI', system-ui, sans-serif",
    position: 'relative',
  },
  header: {
    background: 'linear-gradient(135deg, rgba(255,255,255,0.78) 0%, rgba(248,250,252,0.85) 100%)',
    backdropFilter: 'blur(24px)',
    WebkitBackdropFilter: 'blur(24px)',
    borderBottom: '1px solid rgba(148,163,184,0.18)',
    padding: '18px 32px',
    boxShadow: '0 4px 30px rgba(15, 23, 42, 0.04)',
    position: 'sticky',
    top: 0,
    zIndex: 50,
  },
  headerContent: {
    maxWidth: 1400,
    margin: '0 auto',
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 16,
    flexWrap: 'wrap',
  },
  logoBadge: {
    width: 44,
    height: 44,
    borderRadius: 12,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    background:
      'linear-gradient(135deg, rgba(59,130,246,0.14) 0%, rgba(168,85,247,0.10) 100%)',
    border: '1px solid rgba(59,130,246,0.22)',
    boxShadow: '0 6px 18px rgba(59,130,246,0.18)',
  },
  title: {
    fontSize: 24,
    fontWeight: 800,
    margin: 0,
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    letterSpacing: -0.5,
    lineHeight: 1.1,
  },
  titleGradient: {
    background: 'linear-gradient(135deg, #1e293b 0%, #3b82f6 60%, #a855f7 100%)',
    WebkitBackgroundClip: 'text',
    WebkitTextFillColor: 'transparent',
    backgroundClip: 'text',
  },
  titleBadge: {
    fontSize: 10,
    background: 'linear-gradient(135deg, rgba(59, 130, 246, 0.14) 0%, rgba(168, 85, 247, 0.14) 100%)',
    color: '#3b82f6',
    padding: '4px 11px',
    borderRadius: 14,
    fontWeight: 700,
    letterSpacing: 0.6,
    border: '1px solid rgba(59, 130, 246, 0.25)',
    textTransform: 'uppercase',
  },
  subtitle: {
    fontSize: 12,
    color: '#64748b',
    margin: '4px 0 0',
    letterSpacing: 0.4,
    fontWeight: 500,
  },
  headerRight: { display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap' },
  searchWrap: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    background: 'rgba(255,255,255,0.7)',
    border: '1px solid rgba(148,163,184,0.25)',
    borderRadius: 10,
    padding: '8px 12px',
    backdropFilter: 'blur(10px)',
    minWidth: 240,
  },
  searchInput: {
    border: 'none',
    outline: 'none',
    background: 'transparent',
    fontSize: 13,
    color: '#0f172a',
    width: '100%',
  },
  refreshInfo: { display: 'flex', flexDirection: 'column', alignItems: 'flex-end' },
  refreshLabel: { fontSize: 10, color: '#94a3b8', fontWeight: 600, letterSpacing: 0.6, textTransform: 'uppercase' },
  refreshTime: { fontSize: 13, color: '#475569', fontWeight: 700, fontFamily: "'JetBrains Mono', monospace" },
  refreshBtn: {
    background: 'linear-gradient(135deg, rgba(59, 130, 246, 0.12) 0%, rgba(168, 85, 247, 0.10) 100%)',
    border: '1px solid rgba(59, 130, 246, 0.28)',
    color: '#3b82f6',
    padding: '8px 18px',
    borderRadius: 10,
    cursor: 'pointer',
    fontSize: 13,
    fontWeight: 700,
    display: 'inline-flex',
    alignItems: 'center',
    gap: 8,
    backdropFilter: 'blur(10px)',
    boxShadow: '0 4px 14px rgba(59, 130, 246, 0.12)',
  },

  /* ========== STATS ========== */
  statsRow: {
    maxWidth: 1400,
    margin: '32px auto 0',
    padding: '0 32px',
    display: 'grid',
    gridTemplateColumns: 'repeat(4, 1fr)',
    gap: 16,
  },
  statCard: {
    position: 'relative',
    background: 'linear-gradient(135deg, rgba(255,255,255,0.85) 0%, rgba(248,250,252,0.92) 100%)',
    border: '1px solid rgba(148,163,184,0.22)',
    borderRadius: 18,
    padding: '22px 24px',
    backdropFilter: 'blur(18px)',
    boxShadow: '0 8px 32px rgba(15, 23, 42, 0.05)',
    transition: 'box-shadow 0.3s ease',
    overflow: 'hidden',
  },
  statIconWrap: {
    width: 36,
    height: 36,
    borderRadius: 10,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  statNumber: {
    fontSize: 36,
    fontWeight: 800,
    display: 'block',
    lineHeight: 1,
    fontVariantNumeric: 'tabular-nums',
    letterSpacing: -1,
  },
  statLabel: {
    fontSize: 11,
    color: '#64748b',
    marginTop: 8,
    display: 'block',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
    fontWeight: 700,
  },

  /* ========== TABS ========== */
  tabContainer: {
    maxWidth: 1400,
    margin: '32px auto 0',
    padding: '0 32px',
    display: 'flex',
    gap: 4,
    borderBottom: '1px solid rgba(148,163,184,0.18)',
  },
  tab: {
    position: 'relative',
    background: 'transparent',
    border: 'none',
    color: '#64748b',
    padding: '13px 20px',
    fontSize: 13.5,
    fontWeight: 700,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    transition: 'color 0.25s ease',
  },
  tabUnderline: {
    position: 'absolute',
    left: 12,
    right: 12,
    bottom: -1,
    height: 3,
    borderRadius: 3,
  },
  tabCount: {
    fontSize: 11,
    padding: '2px 9px',
    borderRadius: 12,
    fontWeight: 700,
    minWidth: 22,
    textAlign: 'center',
  },

  /* ========== CONTENT ========== */
  content: {
    maxWidth: 1400,
    margin: '24px auto',
    padding: '0 32px 56px',
  },
  errorBox: {
    background: 'linear-gradient(135deg, rgba(239,68,68,0.08) 0%, rgba(220,38,38,0.06) 100%)',
    border: '1px solid rgba(239,68,68,0.25)',
    color: '#dc2626',
    padding: '14px 20px',
    borderRadius: 12,
    marginBottom: 16,
    fontSize: 14,
    fontWeight: 500,
  },
  emptyState: {
    textAlign: 'center',
    padding: '80px 20px',
    color: '#94a3b8',
    fontSize: 16,
  },
  emptyIconWrap: {
    width: 72,
    height: 72,
    margin: '0 auto',
    borderRadius: 18,
    background: 'linear-gradient(135deg, rgba(255,255,255,0.85) 0%, rgba(241,245,249,0.85) 100%)',
    border: '1px solid rgba(148,163,184,0.25)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    boxShadow: '0 8px 24px rgba(15,23,42,0.05)',
  },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(440px, 1fr))',
    gap: 20,
  },

  /* ========== CARD ========== */
  card: {
    background: 'linear-gradient(135deg, rgba(255,255,255,0.92) 0%, rgba(248,250,252,0.95) 100%)',
    border: '1px solid rgba(148,163,184,0.20)',
    borderRadius: 18,
    padding: 0,
    overflow: 'hidden',
    backdropFilter: 'blur(20px)',
    boxShadow: '0 8px 32px rgba(15, 23, 42, 0.06)',
  },
  cardHeader: {
    padding: '16px 22px',
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    borderBottom: '1px solid rgba(148,163,184,0.12)',
    background: 'linear-gradient(135deg, rgba(248,250,252,0.55) 0%, rgba(241,245,249,0.35) 100%)',
  },
  cardConfirmation: {
    fontSize: 14,
    fontWeight: 800,
    color: '#3b82f6',
    letterSpacing: 0.4,
    display: 'inline-flex',
    alignItems: 'center',
    gap: 4,
    marginBottom: 8,
    fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
  },
  statusBadge: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 6,
    padding: '4px 12px',
    borderRadius: 14,
    fontSize: 10,
    fontWeight: 800,
    letterSpacing: 0.6,
    border: '1px solid',
    textTransform: 'uppercase',
  },
  pulseDot: {
    width: 6,
    height: 6,
    borderRadius: '50%',
    animation: 'pulse-ring 1.6s infinite',
  },
  roomBlock: {
    textAlign: 'right',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-end',
    gap: 4,
  },
  roomName: { fontSize: 13, color: '#0f172a', fontWeight: 700 },
  roomCode: {
    fontSize: 10,
    background: 'rgba(59, 130, 246, 0.10)',
    padding: '3px 9px',
    borderRadius: 8,
    color: '#3b82f6',
    fontFamily: "'JetBrains Mono', monospace",
    fontWeight: 700,
    letterSpacing: 0.4,
  },
  guestRow: {
    padding: '14px 22px',
    display: 'flex',
    flexWrap: 'wrap',
    columnGap: 14,
    rowGap: 6,
    fontSize: 13,
    alignItems: 'center',
  },
  guestName: { color: '#0f172a', fontWeight: 700, display: 'inline-flex', alignItems: 'center' },
  guestMeta: {
    color: '#64748b',
    display: 'inline-flex',
    alignItems: 'center',
    gap: 5,
    fontSize: 12.5,
  },
  datesRow: {
    padding: '14px 22px',
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    background: 'linear-gradient(135deg, rgba(248,250,252,0.7) 0%, rgba(241,245,249,0.5) 100%)',
    borderTop: '1px solid rgba(148,163,184,0.12)',
    borderBottom: '1px solid rgba(148,163,184,0.12)',
  },
  dateBlock: { flex: 1 },
  dateLabel: {
    fontSize: 9.5,
    color: '#94a3b8',
    display: 'inline-flex',
    alignItems: 'center',
    gap: 4,
    letterSpacing: 1,
    textTransform: 'uppercase',
    marginBottom: 4,
    fontWeight: 800,
  },
  dateValue: { fontSize: 13, color: '#0f172a', fontWeight: 700, display: 'block' },
  nightsBadge: {
    background: 'linear-gradient(135deg, rgba(59, 130, 246, 0.16) 0%, rgba(99, 102, 241, 0.10) 100%)',
    color: '#3b82f6',
    padding: '5px 12px',
    borderRadius: 10,
    fontSize: 12,
    fontWeight: 800,
    border: '1px solid rgba(59, 130, 246, 0.32)',
    letterSpacing: 0.4,
  },

  /* ========== Services chips ========== */
  servicesRow: {
    padding: '12px 22px',
    borderBottom: '1px solid rgba(148,163,184,0.12)',
    background: 'linear-gradient(135deg, rgba(168,85,247,0.04) 0%, rgba(168,85,247,0.02) 100%)',
  },
  servicesLabel: {
    fontSize: 9.5,
    color: '#a855f7',
    display: 'inline-flex',
    alignItems: 'center',
    gap: 4,
    letterSpacing: 1,
    textTransform: 'uppercase',
    fontWeight: 800,
    marginBottom: 8,
  },
  serviceChips: { display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 4 },
  serviceChip: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 5,
    padding: '4px 10px',
    fontSize: 11.5,
    fontWeight: 600,
    color: '#7c3aed',
    background: 'rgba(168,85,247,0.10)',
    border: '1px solid rgba(168,85,247,0.25)',
    borderRadius: 999,
  },
  serviceChipPrice: {
    background: 'rgba(168,85,247,0.18)',
    color: '#7c3aed',
    padding: '1px 7px',
    marginLeft: 2,
    borderRadius: 8,
    fontSize: 10.5,
    fontWeight: 700,
    fontFamily: "'JetBrains Mono', monospace",
  },

  /* ========== Pricing ========== */
  pricingRow: {
    padding: '14px 22px',
    display: 'grid',
    gridTemplateColumns: 'repeat(4, 1fr)',
    gap: 8,
  },
  priceItem: { textAlign: 'center' },
  priceLabel: {
    fontSize: 9.5,
    color: '#94a3b8',
    display: 'block',
    marginBottom: 4,
    textTransform: 'uppercase',
    letterSpacing: 0.6,
    fontWeight: 800,
  },
  priceValue: { fontSize: 13, color: '#475569', fontWeight: 700, display: 'block' },
  totalItem: { borderLeft: '2px solid rgba(59, 130, 246, 0.22)', paddingLeft: 10 },
  totalValue: {
    fontSize: 16,
    color: '#3b82f6',
    fontWeight: 900,
    fontFamily: "'JetBrains Mono', monospace",
  },

  cancelInfo: {
    padding: '10px 22px',
    fontSize: 12,
    color: '#dc2626',
    background: 'linear-gradient(135deg, rgba(239,68,68,0.08) 0%, rgba(220,38,38,0.04) 100%)',
    borderTop: '1px solid rgba(239,68,68,0.15)',
    fontWeight: 600,
    display: 'flex',
    alignItems: 'center',
  },
  cardFooter: {
    padding: '11px 22px',
    display: 'flex',
    justifyContent: 'space-between',
    fontSize: 11,
    color: '#94a3b8',
    borderTop: '1px solid rgba(148,163,184,0.12)',
    fontWeight: 600,
  },
};
