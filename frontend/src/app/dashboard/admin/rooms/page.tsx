"use client";

import { useCallback, useEffect, useState } from "react";
import { mdiPlus, mdiPencil, mdiDelete, mdiCalendarClock } from "@mdi/js";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import CardBoxModal from "../../../_components/CardBox/Modal";
import Button from "../../../_components/Button";
import StatStrip from "../../../_components/StatStrip";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
import { plural } from "../../../_lib/schedule";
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

  const inputCls = "w-full rounded-md border-gray-300 px-3 py-2 text-sm";
  const items = data?.items ?? [];
  const activeCount = items.filter((r) => r.is_active).length;
  const totalBookings = items.reduce((acc, r) => acc + (r.bookings_count || 0), 0);

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Rooms" description="The registry courses are scheduled into." main>
        <Button icon={mdiPlus} label="New room" color="info" onClick={openCreate} />
      </SectionTitleLineWithButton>

      {error && (
        <div role="alert" className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div>
      )}

      <StatStrip
        stats={[
          { label: "Rooms", value: items.length },
          { label: "Active", value: activeCount },
          { label: `Bookings${data?.semester ? ` (${data.semester} ${data.year})` : ""}`, value: totalBookings },
        ]}
      />

      {/* Term filter */}
      <div className="mb-4 flex flex-wrap items-end gap-x-4 gap-y-3">
        <div>
          <label htmlFor="room-semester" className="mb-1 block text-sm text-gray-700">Semester</label>
          <select id="room-semester" value={semester} onChange={(e) => setSemester(e.target.value)} className={`${inputCls} w-36`}>
            <option value="Spring">Spring</option>
            <option value="Summer">Summer</option>
            <option value="Fall">Fall</option>
          </select>
        </div>
        <div>
          <label htmlFor="room-year" className="mb-1 block text-sm text-gray-700">Year</label>
          <input id="room-year" type="number" value={year} onChange={(e) => setYear(e.target.value)} className={`${inputCls} w-28`} />
        </div>
        <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm sm:min-h-0 sm:pb-2">
          <input type="checkbox" checked={includeInactive} onChange={(e) => setIncludeInactive(e.target.checked)} className="rounded" />
          Show inactive rooms
        </label>
      </div>

      {/* Rooms table */}
      <CardBox className="mb-6" hasTable>
        {loading ? (
          <div className="p-6"><SkeletonRows rows={4} /></div>
        ) : items.length === 0 ? (
          <div className="p-6">
            <EmptyState title="No rooms yet" action={<Button icon={mdiPlus} label="New room" color="info" onClick={openCreate} />}>
              Add the rooms your courses meet in. Scheduling then offers only rooms that are free.
            </EmptyState>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr>
                  <th>Room</th>
                  <th>Building</th>
                  <th>Type</th>
                  <th>Capacity</th>
                  <th>Bookings</th>
                  <th>Status</th>
                  <th><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {items.map((room: RoomWithUsage) => (
                  <tr key={room.id} className={!room.is_active ? "text-gray-600" : ""}>
                    <td data-label="Room" className="font-medium text-ink">{room.name}</td>
                    <td data-label="Building">{room.building || "\u2014"}</td>
                    <td data-label="Type" className="capitalize">{room.room_type}</td>
                    <td data-label="Capacity">{room.capacity ?? "\u2014"}</td>
                    <td data-label="Bookings">{room.bookings_count}</td>
                    <td data-label="Status">
                      <button
                        type="button"
                        onClick={() => toggleActive(room)}
                        aria-pressed={room.is_active}
                        title={room.is_active ? "Click to deactivate" : "Click to activate"}
                        className="-mx-2 inline-flex min-h-9 items-center gap-2 rounded-md px-2 hover:bg-gray-100"
                      >
                        <span aria-hidden="true" className={`h-2 w-2 rounded-full ${room.is_active ? "bg-green-600" : "bg-gray-400"}`} />
                        <span className={room.is_active ? "text-green-700" : "text-gray-700"}>{room.is_active ? "Active" : "Inactive"}</span>
                      </button>
                    </td>
                    <td data-label="Actions">
                      <div className="flex gap-2 lg:justify-end">
                        <Button icon={mdiCalendarClock} small ariaLabel={`See bookings for ${room.name}`} title="Bookings" onClick={() => openOccupancy(room.id)} />
                        <Button icon={mdiPencil} small ariaLabel={`Edit ${room.name}`} title="Edit" onClick={() => openEdit(room)} />
                        <Button icon={mdiDelete} small color="danger" outline ariaLabel={`Delete ${room.name}`} title="Delete" onClick={() => setDeleting(room)} />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardBox>

      {/* Occupancy panel */}
      {(occupancy || occupancyLoading) && (
        <CardBox className="mb-6">
          {occupancyLoading || !occupancy ? (
            <SkeletonRows rows={3} />
          ) : (
            <div>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-xl font-semibold">
                  {occupancy.room.name} <span className="font-normal text-gray-700">&middot; {occupancy.semester} {occupancy.year}</span>
                </h2>
                <p className="text-sm text-gray-700">
                  {plural(occupancy.total_bookings, "booking")} &middot; {occupancy.utilization_percent}% used
                  <button onClick={() => setOccupancy(null)} className="ml-3 font-medium text-blue-700 underline">Close</button>
                </p>
              </div>
              <ul className="divide-y divide-gray-200">
                {occupancy.days.map((d) => (
                  <li key={d.day} className="grid gap-1 py-2.5 text-sm sm:grid-cols-[3.5rem_1fr_minmax(0,16rem)] sm:gap-4">
                    <span className="font-semibold">{d.day}</span>
                    <span className="space-y-0.5">
                      {d.bookings.length === 0 ? (
                        <span className="text-gray-700">Free all day</span>
                      ) : (
                        d.bookings.map((b, i) => (
                          <span key={i} className="block">
                            <span className="font-medium">{b.schedule_time}</span> {b.course_name}
                            {b.instructor_name ? <span className="text-gray-700"> ({b.instructor_name})</span> : null}
                          </span>
                        ))
                      )}
                    </span>
                    <span className="text-green-700">
                      {d.free_windows.length > 0 && <>Free {d.free_windows.join(", ")}</>}
                    </span>
                  </li>
                ))}
              </ul>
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
            <div role="alert" className="mb-3 rounded-md border border-red-200 bg-red-50 p-2 text-sm text-red-800">{formError}</div>
          )}
          <div className="space-y-3">
            <div>
              <label htmlFor="room-name" className="mb-1 block text-sm font-medium">Name *</label>
              <input id="room-name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Room 12" className={inputCls} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium mb-1">Building</label>
                <input value={form.building} onChange={(e) => setForm({ ...form, building: e.target.value })} placeholder="e.g. Main block" className={inputCls} />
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
