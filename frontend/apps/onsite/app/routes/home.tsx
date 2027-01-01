import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, Cpu, RefreshCw, Server } from "lucide-react";
import { CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";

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
  subscribeLiveTelemetry,
  type StreamStatus,
} from "@oyivolt/shared/lib/sse";
import type {
  DeviceSummaryResponse,
  ReadinessResponse,
  ReadingPayload,
  TelemetrySummaryResponse,
} from "@oyivolt/shared/lib/types";

const chartConfig = {
  active_power: { label: "Active Power (W)", color: "var(--chart-1)" },
  voltage: { label: "Voltage (V)", color: "var(--chart-2)" },
} satisfies ChartConfig;

function formatTime(ms: number | null): string {
  if (!ms) return "—";
  return new Date(ms).toLocaleTimeString();
}

export default function OnsiteHomePage() {
  const { authStatus } = useAuth();
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [summary, setSummary] = useState<TelemetrySummaryResponse | null>(null);
  const [devices, setDevices] = useState<DeviceSummaryResponse[]>([]);
  const [readings, setReadings] = useState<ReadingPayload[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [streamStatus, setStreamStatus] = useState<StreamStatus>("connecting");

  const loadData = useCallback(async () => {
    try {
      setError(null);
      const [readyRes, sumRes, devRes, telRes] = await Promise.all([
        fetchReadiness(),
        fetchTelemetrySummary({}),
        fetchDevices(),
        fetchTelemetry({ limit: 30 }),
      ]);
      setReadiness(readyRes);
      setSummary(sumRes);
      setDevices(devRes);
      setReadings(telRes);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load on-site telemetry."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    return subscribeLiveTelemetry({
      deviceId: "*",
      onStatusChange: (status) => setStreamStatus(status),
      onReading: (reading) => {
        setReadings((prev) => [reading, ...prev].slice(0, 50));
        setDevices((prev) => {
          const idx = prev.findIndex((d) => d.device_id === reading.device_id);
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
        });
      },
    });
  }, []);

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
          <Button variant="outline" size="sm" onClick={() => void loadData()}>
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
          <AlertDescription>{error}</AlertDescription>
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
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Time</TableHead>
                    <TableHead>Device</TableHead>
                    <TableHead className="text-right">Voltage</TableHead>
                    <TableHead className="text-right">Current</TableHead>
                    <TableHead className="text-right">Power</TableHead>
                    <TableHead className="text-right">Energy</TableHead>
                    <TableHead className="text-right">PF</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {readings.slice(0, 20).map((r, idx) => (
                    <TableRow
                      key={`${r.device_id}-${r.timestamp_unix_ms ?? idx}-${idx}`}
                    >
                      <TableCell className="text-xs text-muted-foreground">
                        {formatTime(r.timestamp_unix_ms)}
                      </TableCell>
                      <TableCell className="font-medium">
                        {r.device_id}
                      </TableCell>
                      <TableCell className="text-right">
                        {r.voltage.toFixed(1)} V
                      </TableCell>
                      <TableCell className="text-right">
                        {r.current.toFixed(2)} A
                      </TableCell>
                      <TableCell className="text-right">
                        {r.active_power.toFixed(1)} W
                      </TableCell>
                      <TableCell className="text-right">
                        {r.energy.toFixed(3)} kWh
                      </TableCell>
                      <TableCell className="text-right">
                        {r.power_factor.toFixed(2)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
