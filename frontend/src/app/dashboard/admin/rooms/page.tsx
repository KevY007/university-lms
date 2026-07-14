"use client";

import { useCallback, useEffect, useState } from "react";
import { mdiDoorOpen, mdiPlus, mdiPencil, mdiDelete, mdiCalendarClock, mdiRefresh } from "@mdi/js";
import Icon from "@mdi/react";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import CardBoxModal from "../../../_components/CardBox/Modal";
import Button from "../../../_components/Button";
import {
  ApiError,
  Room,
  RoomOccupancy,
  RoomWithUsage,
  RoomsResponse,
  createRoom,
  deleteRoom,
  fetchCurrentSemester,
  fetchRoomOccupancy,
  fetchRooms,
  updateRoom,
} from "@/lib/api";

const ROOM_TYPES = ["classroom", "lab", "auditorium", "other"];

const emptyForm = { name: "", building: "", capacity: "", room_type: "classroom", notes: "" };

export default function AdminRoomsPage() {
  const [data, setData] = useState<RoomsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [semester, setSemester] = useState<string>("");
  const [year, setYear] = useState<string>("");
  const [includeInactive, setIncludeInactive] = useState(true);

  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Room | null>(null);
  const [form, setForm] = useState({ ...emptyForm });
  const [formError, setFormError] = useState<string | null>(null);

  const [deleting, setDeleting] = useState<Room | null>(null);

  const [occupancy, setOccupancy] = useState<RoomOccupancy | null>(null);
  const [occupancyLoading, setOccupancyLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params: { semester?: string; year?: number; include_inactive?: boolean } = {
        include_inactive: includeInactive,
      };
      if (semester) params.semester = semester;
      if (year) params.year = parseInt(year);
      const resp = await fetchRooms(params);
      setData(resp);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to load rooms");
    } finally {
      setLoading(false);
    }
  }, [semester, year, includeInactive]);

  useEffect(() => {
    // Default the term filter to the current semester once.
    fetchCurrentSemester()
      .then((cfg) => {
        setSemester(cfg.current_semester);
        setYear(String(cfg.current_year));
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const openCreate = () => {
    setEditing(null);
    setForm({ ...emptyForm });
    setFormError(null);
    setFormOpen(true);
  };

  const openEdit = (room: Room) => {
    setEditing(room);
    setForm({
      name: room.name,
      building: room.building ?? "",
      capacity: room.capacity != null ? String(room.capacity) : "",
      room_type: room.room_type,
      notes: room.notes ?? "",
    });
    setFormError(null);
    setFormOpen(true);
  };

  const submitForm = async () => {
    setFormError(null);
    const payload = {
      name: form.name.trim(),
      building: form.building.trim() || null,
      capacity: form.capacity ? parseInt(form.capacity) : null,
      room_type: form.room_type,
      notes: form.notes.trim() || null,
    };
    try {
      if (editing) {
        await updateRoom(editing.id, payload);
      } else {
        await createRoom(payload);
      }
      setFormOpen(false);
      await load();
      if (occupancy && editing && occupancy.room.id === editing.id) {
        openOccupancy(editing.id);
      }
    } catch (e) {
      setFormError(e instanceof ApiError ? e.message : "Save failed");
    }
  };

  const toggleActive = async (room: Room) => {
    setError(null);
    try {
      await updateRoom(room.id, { is_active: !room.is_active });
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Update failed");
    }
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setError(null);
    try {
      await deleteRoom(deleting.id);
      if (occupancy?.room.id === deleting.id) setOccupancy(null);
      setDeleting(null);
      await load();
    } catch (e) {
      setDeleting(null);
      setError(e instanceof ApiError ? e.message : "Delete failed");
    }
  };

  const openOccupancy = async (roomId: number) => {
    setOccupancyLoading(true);
    try {
      const params: { semester?: string; year?: number } = {};
      if (semester) params.semester = semester;
      if (year) params.year = parseInt(year);
      setOccupancy(await fetchRoomOccupancy(roomId, params));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to load occupancy");
    } finally {
      setOccupancyLoading(false);
    }
  };

  const inputCls =
    "px-2 py-1.5 border rounded-md text-sm w-full dark:border-slate-600 dark:bg-slate-800";
  const items = data?.items ?? [];
  const activeCount = items.filter((r) => r.is_active).length;
  const totalBookings = items.reduce((acc, r) => acc + (r.bookings_count || 0), 0);

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiDoorOpen} title="Room Management" main>
        <Button icon={mdiPlus} label="New Room" color="info" onClick={openCreate} small />
      </SectionTitleLineWithButton>

      {error && (
        <div className="p-4 text-red-600 bg-red-50 dark:bg-red-900/20 dark:text-red-400 rounded mb-4">{error}</div>
      )}

      {/* Stats */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-4">
        <CardBox><div className="text-center"><div className="text-2xl font-bold">{items.length}</div><div className="text-sm text-gray-500">Rooms</div></div></CardBox>
        <CardBox><div className="text-center"><div className="text-2xl font-bold">{activeCount}</div><div className="text-sm text-gray-500">Active</div></div></CardBox>
        <CardBox><div className="text-center"><div className="text-2xl font-bold">{totalBookings}</div><div className="text-sm text-gray-500">Bookings ({data?.semester} {data?.year})</div></div></CardBox>
      </div>

      {/* Term filter */}
      <CardBox className="mb-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-xs font-medium mb-1">Semester</label>
            <select value={semester} onChange={(e) => setSemester(e.target.value)} className={inputCls}>
              <option value="Spring">Spring</option>
              <option value="Summer">Summer</option>
              <option value="Fall">Fall</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Year</label>
            <input type="number" value={year} onChange={(e) => setYear(e.target.value)} className={`${inputCls} w-28`} />
          </div>
          <label className="flex items-center gap-2 text-sm pb-2 cursor-pointer">
            <input type="checkbox" checked={includeInactive} onChange={(e) => setIncludeInactive(e.target.checked)} className="rounded" />
            Show inactive
          </label>
          <Button icon={mdiRefresh} label="Refresh" onClick={load} small color="lightDark" />
        </div>
      </CardBox>

      {/* Rooms table */}
      <CardBox className="mb-6" hasTable>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead>
              <tr className="bg-gray-50 dark:bg-slate-800 text-left text-xs uppercase text-gray-500">
                <th className="px-4 py-3">Room</th>
                <th className="px-4 py-3">Building</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Capacity</th>
                <th className="px-4 py-3">Bookings</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
              {loading ? (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400">Loading rooms…</td></tr>
              ) : items.length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400">No rooms yet — create the first one.</td></tr>
              ) : (
                items.map((room: RoomWithUsage) => (
                  <tr key={room.id} className={!room.is_active ? "opacity-60" : ""}>
                    <td data-label="Room" className="px-4 py-3 font-medium">{room.name}</td>
                    <td data-label="Building" className="px-4 py-3">{room.building || "—"}</td>
                    <td data-label="Type" className="px-4 py-3 capitalize">{room.room_type}</td>
                    <td data-label="Capacity" className="px-4 py-3">{room.capacity ?? "—"}</td>
                    <td data-label="Bookings" className="px-4 py-3">{room.bookings_count}</td>
                    <td data-label="Status" className="px-4 py-3">
                      <button
                        onClick={() => toggleActive(room)}
                        className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                          room.is_active
                            ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                            : "bg-gray-200 text-gray-600 dark:bg-slate-700 dark:text-slate-300"
                        }`}
                        title="Toggle active"
                      >
                        {room.is_active ? "Active" : "Inactive"}
                      </button>
                    </td>
                    <td data-label="Actions" className="px-4 py-3">
                      <div className="flex gap-1">
                        <Button icon={mdiCalendarClock} small color="info" outline onClick={() => openOccupancy(room.id)} />
                        <Button icon={mdiPencil} small color="lightDark" outline onClick={() => openEdit(room)} />
                        <Button icon={mdiDelete} small color="danger" outline onClick={() => setDeleting(room)} />
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </CardBox>

      {/* Occupancy panel */}
      {(occupancy || occupancyLoading) && (
        <CardBox className="mb-6">
          {occupancyLoading || !occupancy ? (
            <p className="text-gray-400 text-sm">Loading occupancy…</p>
          ) : (
            <div>
              <div className="flex items-center justify-between mb-3">
                <h3 className="font-semibold flex items-center gap-2">
                  <Icon path={mdiCalendarClock} size={0.8} />
                  {occupancy.room.name} — {occupancy.semester} {occupancy.year}
                </h3>
                <div className="text-sm text-gray-500">
                  {occupancy.total_bookings} booking{occupancy.total_bookings === 1 ? "" : "s"} · {occupancy.utilization_percent}% utilized
                  <button onClick={() => setOccupancy(null)} className="ml-3 text-xs text-blue-600 hover:underline">close</button>
                </div>
              </div>
              <div className="space-y-2">
                {occupancy.days.map((d) => (
                  <div key={d.day} className="flex flex-col sm:flex-row sm:items-start gap-1 sm:gap-3 border-b border-gray-100 dark:border-slate-700 pb-2">
                    <div className="w-12 font-medium text-sm shrink-0">{d.day}</div>
                    <div className="flex-1 flex flex-wrap gap-1.5">
                      {d.bookings.length === 0 ? (
                        <span className="text-xs text-gray-400">Free all day</span>
                      ) : (
                        d.bookings.map((b, i) => (
                          <span key={i} className="px-2 py-1 rounded bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300 text-xs">
                            {b.schedule_time} · {b.course_name}{b.instructor_name ? ` (${b.instructor_name})` : ""}
                          </span>
                        ))
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1 sm:max-w-[40%]">
                      {d.free_windows.map((w, i) => (
                        <span key={i} className="px-1.5 py-0.5 rounded bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-400 text-[11px]">
                          free {w}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </CardBox>
      )}

      {/* Create / edit modal */}
      {formOpen && (
        <CardBoxModal
          title={editing ? `Edit Room — ${editing.name}` : "New Room"}
          buttonColor="info"
          buttonLabel={editing ? "Save" : "Create"}
          isActive={formOpen}
          onConfirm={submitForm}
          onCancel={() => setFormOpen(false)}
        >
          {formError && (
            <div className="mb-3 p-2 bg-red-100 text-red-700 rounded dark:bg-red-900/20 dark:text-red-400 text-sm">{formError}</div>
          )}
          <div className="space-y-3">
            <div>
              <label className="block text-sm font-medium mb-1">Name *</label>
              <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. CS-201" className={inputCls} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium mb-1">Building</label>
                <input value={form.building} onChange={(e) => setForm({ ...form, building: e.target.value })} placeholder="e.g. CS Block" className={inputCls} />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Capacity</label>
                <input type="number" min={1} value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} className={inputCls} />
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Type</label>
              <select value={form.room_type} onChange={(e) => setForm({ ...form, room_type: e.target.value })} className={inputCls}>
                {ROOM_TYPES.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Notes</label>
              <textarea value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} rows={2} className={inputCls} />
            </div>
          </div>
        </CardBoxModal>
      )}

      {/* Delete confirm */}
      {deleting && (
        <CardBoxModal
          title={`Delete room ${deleting.name}?`}
          buttonColor="danger"
          buttonLabel="Delete"
          isActive={!!deleting}
          onConfirm={confirmDelete}
          onCancel={() => setDeleting(null)}
        >
          <p className="text-sm">
            This permanently removes the room from the registry. Rooms still referenced by course
            schedules cannot be deleted — deactivate them instead to hide them from the picker.
          </p>
        </CardBoxModal>
      )}
    </SectionMain>
  );
}
