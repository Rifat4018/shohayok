# Going live

## 1. Applink
1. Create an SP account at user.applink.com.bd and verify your Banglalink number.
2. Create the application with SMS, USSD, Subscription, CaaS and OTP (guide: dev.applink.com.bd/docs/provisioning).
3. Callback URLs (replace YOUR-HOST):
   `https://YOUR-HOST/ussd/receive`, `/sms/receive`, `/subscription/notify`, `/caas/chargingNotification`, `/sms/report`
4. After approval: Application ID on the portal, API key by email → paste both in **Applink & AI** → Save → Test connection.
5. If you see E1303 (IP not allowed) or E1343 (number not whitelisted), email support@applink.com.bd.

## 2. Testing from your PC
```
python run.py              # switch on Callback server on the Applink page
ngrok http 8080            # gives a public https address for YOUR-HOST
```

## 3. Production on a VPS (Ubuntu)
```
sudo apt install python3
git clone <your repo> /opt/shohayok && cd /opt/shohayok
# copy data/config.json from your PC (it holds your keys) or edit it
python3 run_server.py --port 8080          # test
sudo cp deploy/shohayok.service /etc/systemd/system/ && sudo systemctl enable --now shohayok
```
Put nginx or Caddy in front for HTTPS (Caddy: `reverse_proxy localhost:8080`).
Docker alternative: `docker build -t shohayok -f deploy/Dockerfile . && docker run -d -p 8080:8080 -v $PWD/data:/app/data shohayok`
