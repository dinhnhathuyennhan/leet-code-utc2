import { AdminStageEditor } from "@/components/admin/roadmap/admin-stage-editor";

export default async function AdminStagePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  // `key`: mở chặng khác thì bỏ hẳn nội dung đang sửa của chặng cũ.
  return <AdminStageEditor key={id} id={Number(id)} />;
}
