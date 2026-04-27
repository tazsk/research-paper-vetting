# Deployment Guide

This guide will help you deploy the Research Paper Vetting System with:
- **Frontend**: Vercel
- **Backend**: Render

## Prerequisites

- GitHub account with the project repository pushed
- Vercel account (sign up at [vercel.com](https://vercel.com))
- Render account (sign up at [render.com](https://render.com))

---

## Step 1: Deploy Backend to Render

### 1.1 Prepare the Backend

The backend is already configured with:
- `requirements.txt` - Python dependencies
- `render.yaml` - Render service configuration

### 1.2 Deploy to Render

1. Go to [render.com](https://render.com) and log in
2. Click **"New +"** → **"Web Service"**
3. Connect your GitHub repository
4. Select the `backend` directory as the root directory
5. Configure the service:
   - **Name**: `research-paper-vetting-backend` (or your preferred name)
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn app:app`
   - **Instance Type**: Free (or paid if needed)
6. Click **"Create Web Service"**

### 1.3 Get the Backend URL

After deployment completes, Render will provide a URL like:
```
https://research-paper-vetting-backend.onrender.com
```

**Copy this URL** - you'll need it for the frontend deployment.

---

## Step 2: Deploy Frontend to Vercel

### 2.1 Prepare the Frontend

The frontend is already configured with:
- `vercel.json` - Vercel configuration
- `.env.example` - Environment variable template

### 2.2 Deploy to Vercel

1. Go to [vercel.com](https://vercel.com) and log in
2. Click **"Add New..."** → **"Project"**
3. Import your GitHub repository
4. Configure the project:
   - **Framework Preset**: Create React App
   - **Root Directory**: `frontend`
   - **Environment Variables**:
     - Name: `REACT_APP_API_URL`
     - Value: `https://your-backend-url.onrender.com` (replace with your actual Render URL from Step 1.3)
5. Click **"Deploy"**

### 2.3 Verify Deployment

After deployment completes, Vercel will provide a URL like:
```
https://research-paper-vetting.vercel.app
```

Open this URL in your browser and test the application.

---

## Step 3: Configure CORS (if needed)

The backend already has CORS enabled with `flask-cors`. If you encounter CORS issues in production:

1. Go to your Render dashboard
2. Navigate to your backend service
3. Add an environment variable:
   - Name: `ALLOWED_ORIGINS`
   - Value: `https://your-frontend-url.vercel.app`
4. Redeploy the backend

---

## Step 4: Update Environment Variables (Optional)

If you need to change the backend URL after initial deployment:

1. Go to your Vercel project dashboard
2. Navigate to **Settings** → **Environment Variables**
3. Update `REACT_APP_API_URL` with the new backend URL
4. Redeploy the frontend

---

## Local Development

To run the app locally:

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

### Frontend
```bash
cd frontend
npm install
npm start
```

The frontend will use `http://127.0.0.1:5000` by default for local development.

---

## Troubleshooting

### Backend Issues

- **Build fails**: Check that all dependencies in `requirements.txt` are correct
- **Runtime error**: Check Render logs in the dashboard
- **CORS errors**: Ensure `flask-cors` is properly configured

### Frontend Issues

- **API connection errors**: Verify `REACT_APP_API_URL` is set correctly in Vercel
- **Build fails**: Check that the frontend builds locally with `npm run build`
- **Blank page**: Check browser console for errors

### Model Files

The backend expects model files in the `backend/models/` directory. Ensure these files are:
1. Included in your Git repository
2. Or uploaded to Render's persistent disk (configured in `render.yaml`)

---

## Cost Considerations

- **Render Free Tier**: Limited hours, may spin down with inactivity
- **Vercel Free Tier**: Generous limits for personal projects
- **Paid tiers**: Recommended for production use with higher traffic

---

## Next Steps

1. Test the deployed application thoroughly
2. Set up monitoring and error tracking (e.g., Sentry, LogRocket)
3. Configure custom domains if needed
4. Set up CI/CD pipelines for automated testing
5. Add rate limiting and authentication for production security
