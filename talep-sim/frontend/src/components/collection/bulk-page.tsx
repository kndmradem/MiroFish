"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { BrandCard } from "@/components/collection/brand-card";
import { ImportStep } from "@/components/collection/import-step";
import { CollectionResults } from "@/components/collection/results";
import { RunPanel } from "@/components/collection/run-panel";
import {
  deleteCollection, getCollection, getResult, listCollections,
  type Collection, type CollectionListRow, type CollectionResult, type Kind,
} from "@/lib/collection-api";
import { useAsistanBaglam } from "@/components/asistan/asistan";

const TEXT: Record<Kind, { title: string; desc: string; pick: string; fresh: string }> = {
  koleksiyon: {
    title: "Koleksiyon değerlendirme",
    desc: "Koleksiyonun bütün ürünlerini Excel ve görsellerle yükleyin. Her bölgede aynı kişiler bütün ürünlere bakar; ürün ürün ve koleksiyon geneli sonuç, önerilen fiyat ve üret / azalt / üretme kararı çıkar.",
    pick: "Kayıtlı koleksiyonlar…",
    fresh: "Yeni koleksiyon",
  },
  bagimsiz: {
    title: "Toplu ürün değerlendirme",
    desc: "Bir koleksiyona bağlı olmayan ürünleri aynı Excel şablonu ve görsellerle toplu yükleyin. Panel her ürünü ayrı ayrı, tekli ekrandaki gibi değerlendirir; her ürün için önerilen fiyat ve üret / azalt / üretme kararı çıkar.",
    pick: "Kayıtlı listeler…",
    fresh: "Yeni liste",
  },
};

/** Toplu yükleme ekranı. kind=koleksiyon: aynı panel bütün ürünlere bakar. kind=bagimsiz: her ürün ayrı değerlendirilir. */
export function BulkPage({ kind }: { kind: Kind }) {
  const KEY = `talep-sim-${kind}`;
  const t = TEXT[kind];
  const remember = useCallback((id: string | null) => {
    try { if (id) localStorage.setItem(KEY, id); else localStorage.removeItem(KEY); } catch { /* yok say */ }
  }, [KEY]);
  const [list, setList] = useState<CollectionListRow[]>([]);
  const [col, setCol] = useState<Collection | null>(null);
  const [result, setResult] = useState<CollectionResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Asistan: açık listenin sonucu sunucudan okunur (yalnızca kimlik gönderilir)
  useAsistanBaglam({ tur: kind === "koleksiyon" ? "koleksiyon" : "toplu", cid: result ? col?.id : undefined });

  const open = useCallback(async (id: string | null) => {
    setError(null);
    setResult(null);
    remember(id);
    if (!id) { setCol(null); return; }
    try {
      const c = await getCollection(id);
      if ((c.meta.kind ?? "koleksiyon") !== kind) { setCol(null); remember(null); return; }
      setCol(c);
      const r = await getResult(id);
      setResult(r.summary.n_evaluated > 0 ? r : null);
    } catch (e) {
      setCol(null);
      remember(null);
      const msg = e instanceof Error ? e.message : String(e);
      // tarayıcının hatırladığı koleksiyon silinmişse sessizce boş ekrana dön
      if (!msg.includes("bulunamadı")) setError(msg);
    }
  }, [kind, remember]);

  useEffect(() => {
    listCollections(kind).then(setList).catch((e) => setError(`API'ye ulaşılamadı: ${e.message ?? e}`));
    let saved: string | null = null;
    try { saved = localStorage.getItem(KEY); } catch { /* yok say */ }
    if (saved) open(saved);
  }, [open, KEY, kind]);

  const refresh = useCallback(async () => {
    if (!col) return;
    try {
      const r = await getResult(col.id);
      setResult(r.summary.n_evaluated > 0 ? r : null);
      setList(await listCollections(kind));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [col, kind]);

  const remove = useCallback(async () => {
    if (!col) return;
    const ok = window.confirm(`"${col.meta.name}" ve ona ait bütün sonuçlar, ajan cevapları ve görseller kalıcı olarak silinecek. Emin misiniz?`);
    if (!ok) return;
    setError(null);
    try {
      await deleteCollection(col.id);
      setCol(null);
      setResult(null);
      remember(null);
      setList(await listCollections(kind));
    } catch (e) {
      setError(`Silinemedi: ${e instanceof Error ? e.message : String(e)}`);
    }
  }, [col, kind, remember]);

  return (
    <main className="mx-auto grid max-w-7xl gap-4 p-4 md:p-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="grid gap-1">
          <p className="text-xs font-medium tracking-wide text-primary uppercase">{kind === "koleksiyon" ? "Koleksiyon" : "Toplu ürün"}</p>
          <h1 className="text-2xl font-semibold tracking-tight">{t.title}</h1>
          <p className="max-w-4xl text-sm text-muted-foreground">
            {t.desc} Excel şablonu iki ekranda da aynıdır ve satış fiyatı istemez: fiyatı sistem önerir.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {list.length > 0 && (
            <select className="h-9 max-w-72 rounded-md border bg-background px-2 text-sm" value={col?.id ?? ""} onChange={(e) => open(e.target.value || null)}>
              <option value="">{t.pick}</option>
              {list.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.items} ürün · {c.status}</option>)}
            </select>
          )}
          {col && <Button variant="outline" onClick={() => open(null)}><Plus className="size-4" />{t.fresh}</Button>}
          {col && (
            <Button variant="outline" className="text-rose-700 hover:bg-rose-50 hover:text-rose-800" onClick={remove}>
              <Trash2 className="size-4" />Sil
            </Button>
          )}
        </div>
      </div>
      {error && <div className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}

      {!col && <ImportStep kind={kind} onSaved={(c) => { setCol(c); remember(c.id); listCollections(kind).then(setList).catch(() => {}); }} />}
      {col && (
        <>
          <div className="rounded-xl border bg-card p-4 text-sm shadow-xs">
            <b>{col.meta.name}</b>{kind === "bagimsiz" && " (bağımsız ürünler, her biri ayrı panel)"} {col.meta.season && `· ${col.meta.season}`} · {col.items.length} ürün · {col.meta.target_regions.join(", ")}
            {col.meta.brand ? ` · marka ${col.meta.brand}` : " · marka girilmedi (nötr)"}
            {col.meta.total_budget ? ` · bütçe ${col.meta.total_budget.toLocaleString("tr-TR")} ${col.meta.currency}` : " · bütçe girilmedi"}
          </div>
          <div className="grid gap-4 lg:grid-cols-[420px_1fr]">
            <BrandCard key={col.id} col={col} onSaved={(c) => { setCol(c); refresh(); }} />
            <RunPanel col={col} onFinished={refresh} />
          </div>
          {result && <CollectionResults base={result} />}
        </>
      )}
    </main>
  );
}
