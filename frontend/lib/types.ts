// docs/api-specification.md의 타입. 금액·가격·비율은 Decimal 문자열, 수량은 정수.
export type Decimal = string;

export interface User {
  id: number;
  email: string;
  nickname: string;
  is_admin: boolean;
  created_at: string;
}

export interface Account {
  id: number;
  currency: string;
  balance: Decimal;
  reserved_amount: Decimal;
  available: Decimal;
  initial_cash: Decimal;
  created_at: string;
}

export interface Asset {
  id: number;
  symbol: string;
  name: string;
  market: "KOSPI" | "KOSDAQ";
  currency: string;
  is_active: boolean;
}

export interface Quote {
  symbol: string;
  price: Decimal;
  open: Decimal;
  high: Decimal;
  low: Decimal;
  change: Decimal;
  change_rate: Decimal;
  volume: number;
  currency: string;
  source: string;
  is_realtime: boolean;
  captured_at: string;
}

export interface MarketStatus {
  is_open: boolean;
  closes_at: string | null;
  next_open_at: string | null;
}

export type Side = "BUY" | "SELL";
export type OrderStatus = "PENDING" | "FILLED" | "REJECTED" | "CANCELED" | "EXPIRED";
export type OrderType = "MARKET" | "LIMIT";

export interface Order {
  id: number;
  client_order_id: string;
  symbol: string;
  name: string;
  side: Side;
  order_type: OrderType;
  limit_price: Decimal | null;
  quantity: number;
  filled_quantity: number;
  status: OrderStatus;
  reference_price: Decimal | null;
  reserved_amount: Decimal;
  reject_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface Trade {
  id: number;
  order_id: number;
  symbol: string;
  name: string;
  side: Side;
  quantity: number;
  price: Decimal;
  currency: string;
  fee: Decimal;
  total_amount: Decimal;
  realized_pnl: Decimal | null;
  created_at: string;
}

export interface Holding {
  symbol: string;
  name: string;
  quantity: number;
  reserved_quantity: number;
  total_cost: Decimal;
  average_price: Decimal;
  current_price: Decimal | null;
  value: Decimal | null;
  unrealized_pnl: Decimal | null;
  return_rate: Decimal | null;
  quote_captured_at: string | null;
}

export interface Portfolio {
  balance: Decimal;
  reserved_amount: Decimal;
  available: Decimal;
  holdings_value: Decimal;
  total_value: Decimal;
  unrealized_pnl: Decimal;
  realized_pnl: Decimal;
  principal: Decimal;
  return_rate: Decimal;
  usd_balance: Decimal;
  usd_value_krw: Decimal;
  fx_rate: Decimal | null;
  fx_unrealized_pnl: Decimal;
  fx_realized_pnl: Decimal;
  holdings: Holding[];
}

export interface Snapshot {
  snapshot_date: string;
  cash_value: Decimal;
  holdings_value: Decimal;
  total_value: Decimal;
}

export interface RankingEntry {
  rank: number;
  nickname: string;
  total_value: Decimal;
  return_rate: Decimal;
  is_me: boolean;
}

export interface WatchItem {
  symbol: string;
  name: string;
  market: Asset["market"];
  created_at: string;
}

export type NotificationType = "ORDER_FILLED" | "ORDER_EXPIRED" | "ORDER_REJECTED" | "CASH_GRANT";

export interface Notification {
  id: number;
  type: NotificationType;
  message: string;
  order_id: number | null;
  is_read: boolean;
  created_at: string;
}

export interface NotificationPage extends Page<Notification> {
  unread_count: number;
}

export interface AdminUser {
  id: number;
  email: string;
  nickname: string;
  is_admin: boolean;
  is_active: boolean;
  balance: Decimal;
  created_at: string;
}

export type Currency = "KRW" | "USD";

export interface FxRate {
  base_currency: "USD";
  quote_currency: "KRW";
  rate: Decimal;
  source: string;
  captured_at: string;
}

export interface FxExchange {
  id: number;
  client_exchange_id: string;
  from_currency: Currency;
  to_currency: Currency;
  from_amount: Decimal;
  to_amount: Decimal;
  rate: Decimal;
  fee: Decimal;
  realized_pnl: Decimal | null;
  created_at: string;
}

export interface FxWallet {
  krw_available: Decimal;
  usd_balance: Decimal;
  usd_cost_krw: Decimal;
  usd_value_krw: Decimal | null;
  unrealized_pnl: Decimal | null;
  realized_pnl: Decimal;
}

export interface Page<T> {
  items: T[];
  total: number;
}
