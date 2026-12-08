import type { ReactNode } from "react";

import { useSession } from "./session";

/**
 * Shows `children` when the signed-in person holds any of `anyOf`, and `otherwise` when not. This
 * decides only what is shown; the API refuses anything the permissions do not allow.
 */
export function RequirePermission({
  anyOf,
  otherwise,
  children,
}: {
  anyOf: readonly string[];
  otherwise: ReactNode;
  children: ReactNode;
}) {
  const { permissions } = useSession();
  return permissions.some((permission) => anyOf.includes(permission)) ? children : otherwise;
}
