import { describe, expect, it } from "vitest";
import { trackPoints } from "./track";

const at = (points?: { arrival: string | null; pickup: string | null }, extra = {}) =>
  trackPoints({ points, ready_for_pickup_at: null, is_finished: false, ...extra });
const keys = (r: ReturnType<typeof at>) => r.items.map((i) => i.point.key);

describe("salon on the status page", () => {
  it("one salon for drop-off and pickup", () => {
    const r = at({ arrival: "zakopane", pickup: "zakopane" });
    expect(r.title).toBe("Twój serwis");
    expect(keys(r)).toEqual(["zakopane"]);
  });
  it("different salons: both, labelled, until the device is ready", () => {
    const p = { arrival: "rabka", pickup: "zakopane" };
    expect(at(p).items.map((i) => [i.role, i.point.key])).toEqual([["Przyjęcie sprzętu", "rabka"], ["Odbiór sprzętu", "zakopane"]]);
    expect(keys(at(p, { ready_for_pickup_at: "2026-12-29T10:00:00Z" }))).toEqual(["zakopane"]);
    expect(keys(at(p, { is_finished: true }))).toEqual(["zakopane"]);
  });
  it("parcel sent back by courier: the salon that has the device", () => {
    expect(keys(at({ arrival: "rabka", pickup: null }))).toEqual(["rabka"]);
  });
  it("unknown point or an older backend: every salon, no guessing", () => {
    for (const p of [undefined, { arrival: null, pickup: null }, { arrival: "x", pickup: "y" }]) {
      expect(at(p).title).toBe("Nasze salony");
      expect(keys(at(p))).toEqual(["rabka", "zakopane"]);
    }
  });
});
