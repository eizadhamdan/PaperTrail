export type ParsedSseEvent = {
  event: string;
  data: string;
};

export function parseSseChunk(
  buffer: string,
): { events: ParsedSseEvent[]; rest: string } {
  const events: ParsedSseEvent[] = [];
  let remaining = buffer;
  let boundary = /\r?\n\r?\n/.exec(remaining);

  while (boundary?.index !== undefined) {
    const block = remaining.slice(0, boundary.index);
    remaining = remaining.slice(boundary.index + boundary[0].length);
    let event = "message";
    const data: string[] = [];
    for (const line of block.split(/\r?\n/)) {
      if (!line || line.startsWith(":")) continue;
      const separator = line.indexOf(":");
      const field = separator < 0 ? line : line.slice(0, separator);
      const value =
        separator < 0 ? "" : line.slice(separator + 1).replace(/^ /, "");
      if (field === "event") event = value;
      if (field === "data") data.push(value);
    }
    if (data.length > 0) events.push({ event, data: data.join("\n") });
    boundary = /\r?\n\r?\n/.exec(remaining);
  }

  return { events, rest: remaining };
}
