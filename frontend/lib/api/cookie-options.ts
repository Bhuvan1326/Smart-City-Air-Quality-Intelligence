import type Cookies from "js-cookie";

export function secureCookieOptions(expiresInDays: number): Cookies.CookieAttributes {
  return {
    expires: expiresInDays,
    path: "/",
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
  };
}
