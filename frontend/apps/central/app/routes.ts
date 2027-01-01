import { type RouteConfig, index, route } from "@react-router/dev/routes";

export default [
  index("routes/home.tsx"),
  route("buildings/:buildingId", "routes/building.tsx"),
  route("admin/users", "routes/admin-users.tsx"),
  route("login", "routes/login.tsx"),
  route("settings", "routes/settings.tsx"),
] satisfies RouteConfig;
