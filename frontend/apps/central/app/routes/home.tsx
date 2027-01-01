import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import {
  Activity,
  ArrowRight,
  Building2,
  Cpu,
  Gauge,
  RefreshCw,
  Zap,
} from "lucide-react";

import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@oyivolt/shared/components/ui/alert";
import { Badge } from "@oyivolt/shared/components/ui/badge";
import { Button } from "@oyivolt/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@oyivolt/shared/components/ui/card";
import { Skeleton } from "@oyivolt/shared/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@oyivolt/shared/components/ui/table";
import { fetchBuildings } from "@oyivolt/shared/lib/api";
import {
  prefetchRouteQuery,
  useQuery,
  useQueryClient,
} from "@oyivolt/shared/lib/query";
import { requireAuth } from "@oyivolt/shared/lib/route-guards";
import {
  subscribeLiveTelemetry,
  type StreamStatus,
} from "@oyivolt/shared/lib/sse";
import type {
  BuildingSummaryResponse,
  ReadingPayload,
} from "@oyivolt/shared/lib/types";

export function meta() {
  return [{ title: "Fleet Overview | OyiVolt Central" }];
}

export async function clientLoader() {
  await requireAuth();
  await prefetchRouteQuery({
    queryKey: ["central", "buildings"],
    queryFn: fetchBuildings,
  });
  return null;
}

function formatTimestamp(ms: number): string {
  if (!ms) return "—";
  return new Date(ms).toLocaleTimeString();
}

export default function CentralHomePage() {
  const queryClient = useQueryClient();
  const [streamStatus, setStreamStatus] = useState<StreamStatus>("connecting");
  const [recentReadings, setRecentReadings] = useState<ReadingPayload[]>([]);

  const buildingsQuery = useQuery({
    queryKey: ["central", "buildings"],
    queryFn: fetchBuildings,
    refetchInterval: 15_000,
  });

  useEffect(() => {
    return subscribeLiveTelemetry({
      deviceId: "*",
      onStatusChange: (status) => setStreamStatus(status),
      onReading: (reading) => {
        setRecentReadings((prev) => [reading, ...prev].slice(0, 8));
        queryClient.setQueryData<BuildingSummaryResponse[]>(
          ["central", "buildings"],
          (prev = []) =>
            prev.map((b) =>
              b.building_id === reading.building_id
                ? {
                    ...b,
                    is_streaming: true,
                    reading_count: b.reading_count + 1,
                    latest_timestamp_ms:
                      reading.timestamp_unix_ms ?? Date.now(),
                  }
                : b
            )
        );
      },
    });
  }, [queryClient]);

  const buildings = useMemo(
    () => buildingsQuery.data ?? [],
    [buildingsQuery.data]
  );
  const loading = buildingsQuery.isLoading;
  const error = buildingsQuery.error;

  const totals = useMemo(() => {
    return buildings.reduce(
      (acc, b) => {
        acc.streaming += b.is_streaming ? 1 : 0;
        acc.devices += b.device_count;
        acc.powerW += b.total_active_power_w;
        acc.energyKwh += b.total_energy_kwh;
        return acc;
      },
      { streaming: 0, devices: 0, powerW: 0, energyKwh: 0 }
    );
  }, [buildings]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">
            Fleet Overview
          </h1>
          <p className="text-sm text-muted-foreground">
            Multi-building electrical telemetry aggregated via gRPC from Place 1
            sites.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Badge variant={streamStatus === "live" ? "default" : "secondary"}>
            <Activity className="size-3" />
            SSE {streamStatus}
          </Badge>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void buildingsQuery.refetch()}
          >
            <RefreshCw data-icon="inline-start" />
            Refresh
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTitle>Unable to reach Place 2 API</AlertTitle>
          <AlertDescription>
            {error instanceof Error
              ? error.message
              : "Failed to load buildings."}
          </AlertDescription>
        </Alert>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Monitored Buildings</CardDescription>
            <CardTitle className="text-2xl">
              {loading ? <Skeleton className="h-8 w-16" /> : buildings.length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            {totals.streaming} currently streaming live
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Active Devices</CardDescription>
            <CardTitle className="text-2xl">
              {loading ? <Skeleton className="h-8 w-16" /> : totals.devices}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            PZEM-004T meters across fleet
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Fleet Active Power</CardDescription>
            <CardTitle className="text-2xl">
              {loading ? (
                <Skeleton className="h-8 w-24" />
              ) : (
                `${totals.powerW.toFixed(1)} W`
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Aggregated instantaneous load
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Cumulative Energy</CardDescription>
            <CardTitle className="text-2xl">
              {loading ? (
                <Skeleton className="h-8 w-24" />
              ) : (
                `${totals.energyKwh.toFixed(2)} kWh`
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Total recorded consumption
          </CardContent>
        </Card>
      </div>

      <div className="flex flex-col gap-3">
        <div className="flex items-center gap-2">
          <Building2 className="size-4 text-muted-foreground" />
          <h2 className="text-lg font-medium">Buildings</h2>
        </div>

        {loading ? (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-44 w-full rounded-xl" />
            ))}
          </div>
        ) : buildings.length === 0 ? (
          <Card>
            <CardContent className="flex flex-col items-center gap-2 py-10 text-center">
              <Building2 className="size-8 text-muted-foreground" />
              <p className="font-medium">No buildings reported yet</p>
              <p className="text-sm text-muted-foreground">
                Start an on-site Place 1 forwarder to see buildings appear here.
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {buildings.map((b) => (
              <Card
                key={b.building_id}
                className="flex flex-col justify-between"
              >
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="text-base">{b.building_id}</CardTitle>
                    <Badge variant={b.is_streaming ? "default" : "secondary"}>
                      {b.is_streaming ? "Streaming" : "Idle"}
                    </Badge>
                  </div>
                  <CardDescription>
                    Last seen {formatTimestamp(b.latest_timestamp_ms)}
                  </CardDescription>
                </CardHeader>

                <CardContent className="grid grid-cols-2 gap-3 text-sm">
                  <div className="flex items-center gap-2">
                    <Cpu className="size-4 text-muted-foreground" />
                    <span>{b.device_count} devices</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Zap className="size-4 text-muted-foreground" />
                    <span>{b.total_active_power_w.toFixed(1)} W</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Gauge className="size-4 text-muted-foreground" />
                    <span>PF {b.avg_power_factor.toFixed(2)}</span>
                  </div>
                  <div className="text-muted-foreground">
                    {b.reading_count.toLocaleString()} readings
                  </div>
                </CardContent>

                <CardFooter>
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full"
                    render={
                      <Link
                        to={`/buildings/${encodeURIComponent(b.building_id)}`}
                      />
                    }
                  >
                    Inspect Building
                    <ArrowRight data-icon="inline-end" />
                  </Button>
                </CardFooter>
              </Card>
            ))}
          </div>
        )}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Live Telemetry Stream</CardTitle>
          <CardDescription>
            Real-time readings arriving at Place 2 over{" "}
            <code>/api/telemetry/live</code>
          </CardDescription>
        </CardHeader>
        <CardContent>
          {recentReadings.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Waiting for live telemetry events...
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Time</TableHead>
                  <TableHead>Building</TableHead>
                  <TableHead>Device</TableHead>
                  <TableHead className="text-right">Voltage</TableHead>
                  <TableHead className="text-right">Current</TableHead>
                  <TableHead className="text-right">Power</TableHead>
                  <TableHead className="text-right">PF</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {recentReadings.map((r, idx) => (
                  <TableRow
                    key={`${r.building_id}-${r.device_id}-${r.timestamp_unix_ms ?? idx}-${idx}`}
                  >
                    <TableCell className="text-xs text-muted-foreground">
                      {formatTimestamp(r.timestamp_unix_ms ?? 0)}
                    </TableCell>
                    <TableCell className="font-medium">
                      {r.building_id}
                    </TableCell>
                    <TableCell>{r.device_id}</TableCell>
                    <TableCell className="text-right">
                      {r.voltage.toFixed(1)} V
                    </TableCell>
                    <TableCell className="text-right">
                      {r.current.toFixed(2)} A
                    </TableCell>
                    <TableCell className="text-right font-medium">
                      {r.active_power.toFixed(1)} W
                    </TableCell>
                    <TableCell className="text-right">
                      {r.power_factor.toFixed(2)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
