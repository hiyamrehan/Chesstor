// @vitest-environment jsdom
// The saved server address lives in localStorage, so these tests need a browser-like environment.
import { afterEach, describe, expect, it } from "vitest";
import { clearServer, normalizeServer, saveServer, serverBase, serverLabel } from "./server";

afterEach(() => clearServer());

describe("server address", () => {
  it("turns a bare IP into a full http URL on port 8000", () => {
    expect(normalizeServer("10.203.164.69")).toBe("http://10.203.164.69:8000");
    expect(normalizeServer("  192.168.1.5/ ")).toBe("http://192.168.1.5:8000");
  });

  it("keeps an explicit port and scheme", () => {
    expect(normalizeServer("10.0.0.2:9000")).toBe("http://10.0.0.2:9000");
    expect(normalizeServer("https://abc.trycloudflare.com")).toBe("https://abc.trycloudflare.com");
  });

  it("treats an empty address as the same origin", () => {
    expect(normalizeServer("")).toBe("");
    expect(serverLabel("")).toBe("this device");
  });

  it("rejects text that is not an address", () => {
    expect(() => normalizeServer("not a host!")).toThrow();
  });

  it("uses the saved address for API calls and remembers it", () => {
    saveServer("10.203.164.69");
    expect(serverBase()).toBe("http://10.203.164.69:8000");
    expect(serverLabel()).toBe("10.203.164.69:8000");
    clearServer();
    expect(serverBase()).not.toBe("http://10.203.164.69:8000");
  });
});
