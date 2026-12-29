import { readPrivate, type Profile, type Workspace } from "@/lib/session";
import { Brand } from "@/components/brand";
import Shell from "@/components/shell";

export default async function Dashboard() {
  const [profile, workspaces] = await Promise.all([
    readPrivate<Profile>("auth/me"),
    readPrivate<Workspace[]>("workspaces"),
  ]);
  const workspace = workspaces.find((w) => w.personal);
  if (!workspace) throw new Error("Missing personal workspace");
  return <Shell brand={<Brand />} profile={profile} workspace={workspace} />;
}
