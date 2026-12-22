/** User returned from auth API */
export interface User {
  id: string;
  email: string;
  full_name: string | null;
}

/** Response from login/register */
export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

/** Email and password, for both signing in and signing up */
export interface Credentials {
  email: string;
  password: string;
}
