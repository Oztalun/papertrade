import { StockDetail } from "@/components/stock-detail";

export default async function StockPage({ params, searchParams }: PageProps<"/stocks/[symbol]">) {
  const { symbol } = await params;
  const { side } = await searchParams;
  return <StockDetail key={symbol} symbol={symbol} initialSide={side === "SELL" ? "SELL" : "BUY"} />;
}
