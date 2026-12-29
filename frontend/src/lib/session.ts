import { cookies } from "next/headers";
import { redirect } from "next/navigation";

export type Profile = { name: string; email: string; id: string };
export type Workspace = {
  id: string;
  name: string;
  created_at: string;
  personal: boolean;
};

export async function readPrivate<T>(path: string): Promise<T> {
  const token = (await cookies()).get("sb_session");
  if (!token) redirect("/login");
  const origin = process.env.API_ORIGIN || "http://127.0.0.1:8000";
  const res = await fetch(origin + "/api/v1/" + path, {
    headers: { Cookie: "sb_session=" + token.value },
    cache: "no-store",
  });
  if (res.status === 401) redirect("/login?expired=1");
  if (!res.ok) throw new Error("Cannot reach workspace");
  return res.json();
}
