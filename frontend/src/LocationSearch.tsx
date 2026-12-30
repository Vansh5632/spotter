import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CircleIcon } from "@phosphor-icons/react/Circle";
import { FlagCheckeredIcon } from "@phosphor-icons/react/FlagCheckered";
import { Input } from "./components/ui/input";
import { searchLocations } from "./api";
import type { Place } from "./types";

export function LocationSearch({
  name,
  place,
  onSelect,
  error,
}: {
  name: "Origin" | "Destination";
  place?: Place;
  onSelect: (place?: Place) => void;
  error?: string;
}) {
  const [input, setInput] = useState(place?.name ?? "");
  const [query, setQuery] = useState("");
  const [focused, setFocused] = useState(false);
  const id = name.toLowerCase();
  const term =
    focused && !place && input.trim().length >= 3 ? input.trim() : "";
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(term), 300);
    return () => window.clearTimeout(timer);
  }, [term]);
  const search = useQuery({
    queryKey: ["location", query],
    queryFn: ({ signal }) => searchLocations(query, signal),
    enabled: query !== "" && term === query,
    retry: false,
    staleTime: 60000,
    refetchOnWindowFocus: false,
  });
  const show = term !== "" && term === query;
  return (
    <div
      className="place"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget))
          setFocused(false);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") setFocused(false);
        if (event.key === "ArrowDown" && show) {
          event.preventDefault();
          event.currentTarget.querySelector("button")?.focus();
        }
      }}
    >
      <label htmlFor={id}>{name}</label>
      <span>
        {name === "Origin" ? (
          <CircleIcon
            size={18}
            weight="bold"
            className="text-primary"
            aria-hidden
          />
        ) : (
          <FlagCheckeredIcon size={18} weight="fill" aria-hidden />
        )}
        <Input
          id={id}
          name={id}
          value={input}
          placeholder="Search city or address…"
          autoComplete="off"
          aria-invalid={!!error}
          aria-describedby={error ? id + "-error" : undefined}
          onFocus={() => setFocused(true)}
          onChange={(event) => {
            setInput(event.target.value);
            onSelect(undefined);
            setFocused(true);
          }}
        />
      </span>
      {error && (
        <p id={id + "-error"} role="alert">
          {error}
        </p>
      )}
      {show && (
        <div className="suggestions">
          {search.isFetching && <p role="status">Searching…</p>}
          {search.error && <p role="alert">{search.error.message}</p>}
          {search.data?.length === 0 && (
            <p role="status">No places found. Try a more specific search.</p>
          )}
          {search.data?.map((item) => (
            <button
              type="button"
              key={
                item.place_id ??
                [item.name, item.latitude, item.longitude].join("/")
              }
              onClick={() => {
                onSelect(item);
                setInput(item.name);
                setFocused(false);
              }}
            >
              <strong>{item.name}</strong>
              <small>
                {item.timezone ?? "Timezone unavailable"} ·{" "}
                {item.latitude.toFixed(3)}, {item.longitude.toFixed(3)}
              </small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
