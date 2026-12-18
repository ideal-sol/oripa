import { ProtectedAdminRoute } from "@/components/permissions/protected-admin-route";
import { AdminShell } from "@/components/shell/admin-shell";
import { GameWorkspace } from "@/components/catalog/game-workspace";

export const metadata = { title: "ゲームガチャ" };

export default function GamePage() {
  return <AdminShell><ProtectedAdminRoute permission="catalog.manage">
    <GameWorkspace />
  </ProtectedAdminRoute></AdminShell>;
}
