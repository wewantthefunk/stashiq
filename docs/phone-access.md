# Using StashIQ from a phone on the same Wi-Fi

The phone must open the **laptop's network address**, not `localhost`. Everything goes through port **3000**; the frontend passes API calls on to the backend.

```bash
./scripts/compose-up.sh up --build -d
```

The script finds this machine's network address (for example `192.0.2.11`) and writes `FRONTEND_BASE_URL` and the CORS settings to `.env` before starting Docker. Run it again when you change networks.

On the phone (for example `192.0.2.12`), open the URL the script prints, such as `http://192.0.2.11:3000`. In the app, **Admin → Mobile** shows the current link, a QR code and a copy button.

[Create the first user](../README.md#run-it-with-docker) from the laptop, then sign in on the phone with the same details.

- Set the address yourself: `STASHIQ_LAN_IP=192.0.2.11 ./scripts/compose-up.sh up -d`
- Use it on the laptop only, without changing `.env`: `STASHIQ_LOCALHOST_ONLY=1 ./scripts/compose-up.sh up`
- See which address would be used: `./scripts/detect-lan-ip.sh`

## If the page won't load

`ERR_TOO_MANY_RETRIES` or "This site can't be reached" is almost never a CORS problem.

1. **Test the connection.** On the phone, open `http://<laptop-ip>:3000/health`. You should see `{"status":"ok"}`. If not, the phone isn't reaching the laptop, so check the firewall and Wi-Fi.

2. **Firewall.** Allow port **3000** on the laptop. UFW is often the cause. This script opens ports 3000 and 8001 in UFW or firewalld:

   ```bash
   sudo ./scripts/open-lan-firewall.sh
   ```

3. **Use plain HTTP:** `http://192.0.2.11:3000`, not `https://`.

4. **Router.** Turn off **AP isolation** or **client isolation**. Guest networks often block traffic between devices.

5. **Use the normal start script.** `compose-up.sh` serves a production build with `vite preview`, which avoids a reload loop on phones. Keep `./scripts/compose-dev.sh up` (hot reload) for the laptop.

## If sign-in fails

Check that `.env` has **no** `VITE_API_URL`. Remove it and run `compose-up.sh` again. At `http://<laptop-ip>:3000` the browser calls `/api` on the same host, so CORS usually doesn't apply. In development the API allows all origins by default (`CORS_ALLOW_ALL=true`).

## Camera

Allow camera access in the browser to scan QR codes. Some devices restrict the camera on plain HTTP addresses.
