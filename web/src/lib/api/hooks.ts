"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "./client";

const NATIONAL = "UZ";

export type Me = {
  id: string;
  email: string;
  full_name: string;
  locale: string;
  platform_role: string | null;
  organization: { id: string; name: string; role: string; kind: string } | null;
};

export const useMe = (enabled = true) =>
  useQuery({
    queryKey: ["me"],
    queryFn: async () => (await unwrap(api.GET("/api/auth/me"))) as Me,
    enabled,
    retry: false,
    staleTime: 5 * 60_000,
  });

export const usePublicStats = () =>
  useQuery({ queryKey: ["public-stats"], queryFn: () => unwrap(api.GET("/api/monitor/public/stats")), retry: 1, staleTime: 60_000 });

export const useOverview = (enabled = true) =>
  useQuery({ queryKey: ["overview"], queryFn: () => unwrap(api.GET("/api/monitor/overview")), enabled });

export const useIndex = (region = NATIONAL, days = 180) =>
  useQuery({
    queryKey: ["index", region, days],
    queryFn: () => unwrap(api.GET("/api/monitor/index", { params: { query: { region, days } } })),
    placeholderData: keepPreviousData,
  });

export const useRegionIndex = () => useQuery({ queryKey: ["index-regions"], queryFn: () => unwrap(api.GET("/api/monitor/index/regions")) });

export const useProducts = (region = NATIONAL) =>
  useQuery({
    queryKey: ["products", region],
    queryFn: () => unwrap(api.GET("/api/monitor/products", { params: { query: { region } } })),
    placeholderData: keepPreviousData,
  });

export const useProduct = (slug: string, region = NATIONAL, days = 180) =>
  useQuery({
    queryKey: ["product", slug, region, days],
    queryFn: () => unwrap(api.GET("/api/monitor/products/{slug}", { params: { path: { slug }, query: { region, days } } })),
    placeholderData: keepPreviousData,
  });

export const useRegions = (product: string) =>
  useQuery({
    queryKey: ["regions", product],
    queryFn: () => unwrap(api.GET("/api/monitor/regions", { params: { query: { product } } })),
    placeholderData: keepPreviousData,
  });

export type CaseFilters = {
  status?: Schemas["CaseOut"]["status"][];
  severity?: Schemas["CaseOut"]["severity"][];
  kind?: Schemas["CaseOut"]["kind"][];
  q?: string;
};

export const useCases = (f: CaseFilters = {}) =>
  useQuery({
    queryKey: ["cases", f],
    queryFn: () =>
      unwrap(
        api.GET("/api/monitor/cases", {
          params: { query: { status: f.status, severity: f.severity, kind: f.kind, q: f.q || undefined } },
          querySerializer: { array: { style: "form", explode: true } },
        }),
      ),
    placeholderData: keepPreviousData,
  });

export const useCase = (id: string) =>
  useQuery({ queryKey: ["case", id], queryFn: () => unwrap(api.GET("/api/monitor/cases/{case_id}", { params: { path: { case_id: id } } })) });

export function useUpdateCase(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["CasePatch"]) => unwrap(api.PATCH("/api/monitor/cases/{case_id}", { params: { path: { case_id: id } }, body })),
    onSuccess: (data) => {
      qc.setQueryData(["case", id], data);
      qc.invalidateQueries({ queryKey: ["cases"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export const useMatch = () =>
  useMutation({ mutationFn: (title: string) => unwrap(api.POST("/api/monitor/match", { body: { title } })) });

export const useListings = (status: "rejected" | "unmatched" | "matched" | "manual") =>
  useQuery({
    queryKey: ["listings", status],
    queryFn: () => unwrap(api.GET("/api/monitor/listings", { params: { query: { status, limit: 200 } } })),
  });

export const useSources = (enabled: boolean) =>
  useQuery({ queryKey: ["sources"], queryFn: () => unwrap(api.GET("/api/monitor/sources")), enabled, retry: false });

export const useRuns = (enabled: boolean) =>
  useQuery({ queryKey: ["runs"], queryFn: () => unwrap(api.GET("/api/monitor/runs", { params: { query: { limit: 8 } } })), enabled, retry: false });

export function useSourceToggle() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      unwrap(api.PATCH("/api/monitor/sources/{source_id}", { params: { path: { source_id: id } }, body: { enabled } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });
}

export function useStartRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/monitor/runs")),
    onSuccess: () => setTimeout(() => qc.invalidateQueries(), 4000),
  });
}

export const MONITOR_ROLES = new Set(["regulator", "super_admin"]);
export const ADMIN_ROLES = new Set(["super_admin"]);
