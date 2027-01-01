import { useEffect, useMemo, useState } from "react";
import { Activity, Cpu, RefreshCw, Server } from "lucide-react";
import { CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";

import {
  DataTable,
  SortableHeader,
  type ColumnDef,
} from "@oyivolt/shared/components/data-table";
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
  CardHeader,
  CardTitle,
} from "@oyivolt/shared/components/ui/card";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@oyivolt/shared/components/ui/chart";
import { Skeleton } from "@oyivolt/shared/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@oyivolt/shared/components/ui/table";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@oyivolt/shared/components/ui/tabs";
import {
  fetchDevices,
  fetchReadiness,
  fetchTelemetry,
  fetchTelemetrySummary,
} from "@oyivolt/shared/lib/api";
import { useAuth } from "@oyivolt/shared/lib/auth";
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
  DeviceSummaryResponse,
  ReadingPayload,
} from "@oyivolt/shared/lib/types";

export function meta() {
  return [{ title: "Local Monitor | OyiVolt On-Site" }];
}

export async function clientLoader() {
  await requireAuth();
  await Promise.all([
    prefetchRouteQuery({
      queryKey: ["onsite", "readiness"],
      queryFn: fetchReadiness,
    }),
    prefetchRouteQuery({
      queryKey: ["onsite", "summary"],
      queryFn: () => fetchTelemetrySummary({}),
    }),
    prefetchRouteQuery({
      queryKey: ["onsite", "devices"],
      queryFn: () => fetchDevices(),
    }),
    prefetchRouteQuery({
      queryKey: ["onsite", "readings"],
      queryFn: () => fetchTelemetry({ limit: 50 }),
    }),
  ]);
  return null;
}

const chartConfig = {
  active_power: { label: "Active Power (W)", color: "var(--chart-1)" },
  voltage: { label: "Voltage (V)", color: "var(--chart-2)" },
} satisfies ChartConfig;

function formatTime(ms: number | null): string {
  if (!ms) return "—";
  return new Date(ms).toLocaleTimeString();
}

const readingColumns: ColumnDef<ReadingPayload>[] = [
  {
    accessorKey: "timestamp_unix_ms",
    header: ({ column }) => (
      <SortableHeader
        label="Time"
        onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
      />
    ),
    cell: ({ row }) => (
      <span className="text-xs text-muted-foreground">
        {formatTime(row.original.timestamp_unix_ms)}
      </span>
    ),
  },
  {
    accessorKey: "device_id",
    header: ({ column }) => (
      <SortableHeader
        label="Device"
        onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
      />
    ),
    cell: ({ row }) => (
      <span className="font-medium">{row.original.device_id}</span>
    ),
  },
  {
    accessorKey: "voltage",
    header: "Voltage",
    cell: ({ row }) => `${row.original.voltage.toFixed(1)} V`,
  },
  {
    accessorKey: "current",
    header: "Current",
    cell: ({ row }) => `${row.original.current.toFixed(2)} A`,
  },
  {
    accessorKey: "active_power",
    header: ({ column }) => (
      <SortableHeader
        label="Power"
        onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
      />
    ),
    cell: ({ row }) => (
      <span className="font-medium">
        {row.original.active_power.toFixed(1)} W
      </span>
    ),
  },
  {
    accessorKey: "energy",
    header: "Energy",
    cell: ({ row }) => `${row.original.energy.toFixed(3)} kWh`,
  },
  {
    accessorKey: "power_factor",
    header: "PF",
    cell: ({ row }) => row.original.power_factor.toFixed(2),
  },
];

export default function OnsiteHomePage() {
  const { authStatus } = useAuth();
  const queryClient = useQueryClient();
  const [streamStatus, setStreamStatus] = useState<StreamStatus>("connecting");

  const readinessQuery = useQuery({
    queryKey: ["onsite", "readiness"],
    queryFn: fetchReadiness,
    refetchInterval: 30_000,
  });

  const summaryQuery = useQuery({
    queryKey: ["onsite", "summary"],
    queryFn: () => fetchTelemetrySummary({}),
    refetchInterval: 15_000,
  });

  const devicesQuery = useQuery({
    queryKey: ["onsite", "devices"],
    queryFn: () => fetchDevices(),
    refetchInterval: 15_000,
  });

  const readingsQuery = useQuery({
    queryKey: ["onsite", "readings"],
    queryFn: () => fetchTelemetry({ limit: 50 }),
  });

  useEffect(() => {
    return subscribeLiveTelemetry({
      deviceId: "*",
      onStatusChange: (status) => setStreamStatus(status),
      onReading: (reading) => {
        queryClient.setQueryData<ReadingPayload[]>(
          ["onsite", "readings"],
          (prev = []) => [reading, ...prev].slice(0, 100)
        );
        queryClient.setQueryData<DeviceSummaryResponse[]>(
          ["onsite", "devices"],
          (prev = []) => {
            const idx = prev.findIndex(
              (d) => d.device_id === reading.device_id
            );
            const updated: DeviceSummaryResponse = {
              device_id: reading.device_id,
              building_id: reading.building_id,
              device_type: reading.device_type,
              last_seen_unix_ms: reading.timestamp_unix_ms ?? Date.now(),
              latest_reading: reading,
            };
            if (idx === -1) return [updated, ...prev];
            const copy = [...prev];
            copy[idx] = updated;
            return copy;
          }
        );
      },
    });
  }, [queryClient]);

  const devices = devicesQuery.data ?? [];
  const readings = useMemo(
    () => readingsQuery.data ?? [],
    [readingsQuery.data]
  );
  const summary = summaryQuery.data;
  const readiness = readinessQuery.data;
  const loading = summaryQuery.isLoading || devicesQuery.isLoading;
  const error = summaryQuery.error ?? devicesQuery.error ?? readingsQuery.error;

  const chartData = useMemo(
    () =>
      [...readings]
        .reverse()
        .slice(-25)
        .map((r) => ({
          time: formatTime(r.timestamp_unix_ms),
          active_power: Number(r.active_power.toFixed(1)),
          voltage: Number(r.voltage.toFixed(1)),
        })),
    [readings]
  );

  const buildingLabel =
    authStatus?.building_id ?? devices[0]?.building_id ?? "On-Site Building";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">
            {buildingLabel} — Local Monitor
          </h1>
          <p className="text-sm text-muted-foreground">
            Place 1 on-site LAN telemetry (MQTT &rarr; PostgreSQL &rarr; gRPC
            forwarder).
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
            onClick={() =>
              void queryClient.invalidateQueries({ queryKey: ["onsite"] })
            }
          >
            <RefreshCw data-icon="inline-start" />
            Refresh
          </Button>
        </div>
      </div>

      {readiness && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-sm font-medium">
              <Server className="size-4 text-muted-foreground" />
              On-Site Subsystem Health
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {Object.entries(readiness.checks).map(([name, state]) => (
              <Badge
                key={name}
                variant={
                  state === "ok" || state === "connected"
                    ? "secondary"
                    : "outline"
                }
              >
                {name}: {state}
              </Badge>
            ))}
          </CardContent>
        </Card>
      )}

      {error && (
        <Alert variant="destructive">
          <AlertTitle>Error loading on-site data</AlertTitle>
          <AlertDescription>
            {error instanceof Error ? error.message : "Request failed"}
          </AlertDescription>
        </Alert>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Avg Active Power</CardDescription>
            <CardTitle className="text-2xl">
              {loading || !summary ? (
                <Skeleton className="h-8 w-20" />
              ) : (
                `${summary.avg_active_power.toFixed(1)} W`
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Peak: {summary ? `${summary.max_active_power.toFixed(1)} W` : "—"}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Avg Voltage</CardDescription>
            <CardTitle className="text-2xl">
              {loading || !summary ? (
                <Skeleton className="h-8 w-20" />
              ) : (
                `${summary.avg_voltage.toFixed(1)} V`
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            AC RMS line voltage
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Avg Current</CardDescription>
            <CardTitle className="text-2xl">
              {loading || !summary ? (
                <Skeleton className="h-8 w-20" />
              ) : (
                `${summary.avg_current.toFixed(2)} A`
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            {devices.length} local meter(s)
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Energy Delta</CardDescription>
            <CardTitle className="text-2xl">
              {loading || !summary ? (
                <Skeleton className="h-8 w-24" />
              ) : (
                `${summary.energy_delta_kwh.toFixed(3)} kWh`
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            {summary ? `${summary.count} local readings` : "—"}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            Live Local Power &amp; Voltage
          </CardTitle>
          <CardDescription>
            Rolling window of the latest 25 readings from the local LAN broker.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {chartData.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              Waiting for local telemetry readings...
            </p>
          ) : (
            <ChartContainer config={chartConfig} className="h-64 w-full">
              <LineChart data={chartData}>
                <CartesianGrid vertical={false} />
                <XAxis
                  dataKey="time"
                  tickLine={false}
                  axisLine={false}
                  tickMargin={8}
                  minTickGap={24}
                />
                <YAxis tickLine={false} axisLine={false} width={48} />
                <ChartTooltip content={<ChartTooltipContent />} />
                <Line
                  dataKey="active_power"
                  type="monotone"
                  stroke="var(--color-active_power)"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  dataKey="voltage"
                  type="monotone"
                  stroke="var(--color-voltage)"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ChartContainer>
          )}
        </CardContent>
      </Card>

      <Tabs defaultValue="devices">
        <TabsList>
          <TabsTrigger value="devices">Devices ({devices.length})</TabsTrigger>
          <TabsTrigger value="readings">
            Readings ({readings.length})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="devices">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Cpu className="size-4 text-muted-foreground" />
                Local PZEM-004T Meters
              </CardTitle>
            </CardHeader>
            <CardContent>
              {devices.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No local devices have reported yet.
                </p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Device ID</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead className="text-right">Voltage</TableHead>
                      <TableHead className="text-right">Current</TableHead>
                      <TableHead className="text-right">Power</TableHead>
                      <TableHead className="text-right">Freq</TableHead>
                      <TableHead className="text-right">Last Seen</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {devices.map((d) => (
                      <TableRow key={d.device_id}>
                        <TableCell className="font-medium">
                          {d.device_id}
                        </TableCell>
                        <TableCell>{d.device_type}</TableCell>
                        <TableCell className="text-right">
                          {d.latest_reading.voltage.toFixed(1)} V
                        </TableCell>
                        <TableCell className="text-right">
                          {d.latest_reading.current.toFixed(2)} A
                        </TableCell>
                        <TableCell className="text-right font-medium">
                          {d.latest_reading.active_power.toFixed(1)} W
                        </TableCell>
                        <TableCell className="text-right">
                          {d.latest_reading.frequency.toFixed(1)} Hz
                        </TableCell>
                        <TableCell className="text-right text-xs text-muted-foreground">
                          {formatTime(d.last_seen_unix_ms)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="readings">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Recent Local Readings</CardTitle>
            </CardHeader>
            <CardContent>
              <DataTable
                columns={readingColumns}
                data={readings}
                searchPlaceholder="Filter by device..."
                pageSize={10}
              />
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
