import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { Activity, ArrowLeft, RefreshCw, Send } from "lucide-react";
import { CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";

import {
  DataTable,
  SortableHeader,
  type ColumnDef,
} from "@oyivolt/shared/components/data-table";
import { RouteErrorView } from "@oyivolt/shared/components/error-state";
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
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@oyivolt/shared/components/ui/field";
import { Input } from "@oyivolt/shared/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@oyivolt/shared/components/ui/select";
import { Skeleton } from "@oyivolt/shared/components/ui/skeleton";
import { toast } from "@oyivolt/shared/components/ui/sonner";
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
  dispatchBuildingCommand,
  fetchBuildingSummary,
  fetchCommandStatus,
  fetchDevices,
  fetchTelemetry,
} from "@oyivolt/shared/lib/api";
import {
  prefetchRouteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@oyivolt/shared/lib/query";
import { requireAuth } from "@oyivolt/shared/lib/route-guards";
import {
  subscribeLiveTelemetry,
  type StreamStatus,
} from "@oyivolt/shared/lib/sse";
import type {
  BuildingCommandResponse,
  DeviceSummaryResponse,
  ReadingPayload,
} from "@oyivolt/shared/lib/types";
import type { Route } from "./+types/building";

export function meta({ params }: Route.MetaArgs) {
  return [{ title: `${params.buildingId} | OyiVolt Central` }];
}

export async function clientLoader({ params }: Route.ClientLoaderArgs) {
  await requireAuth();
  const buildingId = params.buildingId;
  await Promise.all([
    prefetchRouteQuery({
      queryKey: ["central", "building", buildingId, "summary"],
      queryFn: () => fetchBuildingSummary(buildingId),
    }),
    prefetchRouteQuery({
      queryKey: ["central", "building", buildingId, "devices"],
      queryFn: () => fetchDevices(buildingId),
    }),
    prefetchRouteQuery({
      queryKey: ["central", "building", buildingId, "readings"],
      queryFn: () => fetchTelemetry({ building_id: buildingId, limit: 50 }),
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

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  return <RouteErrorView error={error} />;
}

export default function BuildingDetailPage() {
  const { buildingId = "" } = useParams();
  const queryClient = useQueryClient();
  const [streamStatus, setStreamStatus] = useState<StreamStatus>("connecting");

  const [commandType, setCommandType] = useState("SET_SAMPLE_INTERVAL");
  const [intervalSeconds, setIntervalSeconds] = useState("5");
  const [customPayload, setCustomPayload] = useState("{}");
  const [cmdResult, setCmdResult] = useState<BuildingCommandResponse | null>(
    null
  );

  const summaryQuery = useQuery({
    queryKey: ["central", "building", buildingId, "summary"],
    queryFn: () => fetchBuildingSummary(buildingId),
    enabled: Boolean(buildingId),
    refetchInterval: 15_000,
  });

  const devicesQuery = useQuery({
    queryKey: ["central", "building", buildingId, "devices"],
    queryFn: () => fetchDevices(buildingId),
    enabled: Boolean(buildingId),
    refetchInterval: 15_000,
  });

  const readingsQuery = useQuery({
    queryKey: ["central", "building", buildingId, "readings"],
    queryFn: () => fetchTelemetry({ building_id: buildingId, limit: 50 }),
    enabled: Boolean(buildingId),
  });

  useEffect(() => {
    if (!buildingId) return;
    return subscribeLiveTelemetry({
      buildingId,
      deviceId: "*",
      onStatusChange: (status) => setStreamStatus(status),
      onReading: (reading) => {
        queryClient.setQueryData<ReadingPayload[]>(
          ["central", "building", buildingId, "readings"],
          (prev = []) => [reading, ...prev].slice(0, 100)
        );
        queryClient.setQueryData<DeviceSummaryResponse[]>(
          ["central", "building", buildingId, "devices"],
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
  }, [buildingId, queryClient]);

  useEffect(() => {
    if (!cmdResult || cmdResult.status !== "dispatched") return;
    const id = window.setInterval(async () => {
      try {
        const next = await fetchCommandStatus(buildingId, cmdResult.command_id);
        setCmdResult(next);
        if (next.status === "acked") {
          toast.success(`Command ${next.command_type} acknowledged`);
        } else if (next.status === "rejected") {
          toast.error(`Command ${next.command_type} rejected`);
        }
      } catch {
        // ignore transient poll errors
      }
    }, 1500);
    return () => window.clearInterval(id);
  }, [buildingId, cmdResult]);

  const commandMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      dispatchBuildingCommand(buildingId, {
        command_type: commandType,
        payload,
      }),
    onSuccess: (res) => {
      setCmdResult(res);
      toast.success(`Dispatched ${res.command_type} (${res.status})`);
    },
    onError: (err) => {
      toast.error(
        err instanceof Error ? err.message : "Failed to dispatch command."
      );
    },
  });

  const summary = summaryQuery.data;
  const devices = devicesQuery.data ?? [];
  const readings = useMemo(
    () => readingsQuery.data ?? [],
    [readingsQuery.data]
  );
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

  const handleDispatchCommand = (e: FormEvent) => {
    e.preventDefault();
    try {
      const payload: Record<string, unknown> =
        commandType === "SET_SAMPLE_INTERVAL"
          ? { interval_s: Number(intervalSeconds) || 5 }
          : (JSON.parse(customPayload) as Record<string, unknown>);
      commandMutation.mutate(payload);
    } catch {
      toast.error("Invalid JSON payload");
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Button variant="outline" size="icon" render={<Link to="/" />}>
            <ArrowLeft />
          </Button>
          <div className="flex flex-col">
            <h1 className="text-2xl font-semibold tracking-tight">
              {buildingId}
            </h1>
            <p className="text-sm text-muted-foreground">
              Building electrical summary, devices, and gRPC downlink control.
            </p>
          </div>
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
              void queryClient.invalidateQueries({
                queryKey: ["central", "building", buildingId],
              })
            }
          >
            <RefreshCw data-icon="inline-start" />
            Refresh
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTitle>Error loading building telemetry</AlertTitle>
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
            {devices.length} active meter(s)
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
            {summary ? `${summary.count} total readings` : "—"}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            Live Power &amp; Voltage Trend
          </CardTitle>
          <CardDescription>
            Rolling window of the latest 25 readings for {buildingId}.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {chartData.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              No telemetry points available yet.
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
          <TabsTrigger value="control">Downlink Control</TabsTrigger>
        </TabsList>

        <TabsContent value="devices">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Monitored Meters</CardTitle>
            </CardHeader>
            <CardContent>
              {devices.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No devices found for {buildingId}.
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
              <CardTitle className="text-base">Recent Readings</CardTitle>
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

        <TabsContent value="control">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">gRPC Downlink Command</CardTitle>
              <CardDescription>
                Dispatch a command to {buildingId} over the persistent{" "}
                <code>BuildingControl</code> stream.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <form
                onSubmit={handleDispatchCommand}
                className="flex flex-col gap-4"
              >
                <FieldGroup>
                  <Field>
                    <FieldLabel>Command Type</FieldLabel>
                    <Select
                      value={commandType}
                      onValueChange={(val) => {
                        if (val) setCommandType(val);
                      }}
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem value="SET_SAMPLE_INTERVAL">
                            SET_SAMPLE_INTERVAL
                          </SelectItem>
                          <SelectItem value="PING">PING</SelectItem>
                          <SelectItem value="CUSTOM">CUSTOM</SelectItem>
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                  </Field>

                  {commandType === "SET_SAMPLE_INTERVAL" ? (
                    <Field>
                      <FieldLabel htmlFor="interval-s">
                        Sample Interval (seconds)
                      </FieldLabel>
                      <Input
                        id="interval-s"
                        type="number"
                        min={1}
                        max={3600}
                        value={intervalSeconds}
                        onChange={(e) => setIntervalSeconds(e.target.value)}
                      />
                      <FieldDescription>
                        Configures the Place 1 polling / reporting interval.
                      </FieldDescription>
                    </Field>
                  ) : (
                    <Field>
                      <FieldLabel htmlFor="custom-payload">
                        JSON Payload
                      </FieldLabel>
                      <Input
                        id="custom-payload"
                        value={customPayload}
                        onChange={(e) => setCustomPayload(e.target.value)}
                      />
                    </Field>
                  )}
                </FieldGroup>

                <div>
                  <Button type="submit" disabled={commandMutation.isPending}>
                    <Send data-icon="inline-start" />
                    {commandMutation.isPending
                      ? "Dispatching..."
                      : "Dispatch Command"}
                  </Button>
                </div>
              </form>

              {cmdResult && (
                <Alert>
                  <AlertTitle className="flex items-center gap-2">
                    Command {cmdResult.command_type}
                    <Badge variant="secondary">{cmdResult.status}</Badge>
                  </AlertTitle>
                  <AlertDescription>
                    ID: <code>{cmdResult.command_id}</code>
                    {cmdResult.ack_message ? ` — ${cmdResult.ack_message}` : ""}
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
