## Requirements

1. Image blob service

- The backend application needs to give mobile app, endpoint to access different images.
- Those images will be stored in cloud bucket

2. Audio blob service

- Similar to images the ringtones will be stored on the cloud bucket and backend will provide a way to access them.

3. Image Processing Service (https://github.com/Pranshu-Tripathi/face-swapper-backend - to be reused)

- Bucket will have some templates stored.
- Frontend will send a user selfie to signed url in bucket
- Backend will use the template image id and the frontend provided selfie and create a merge for it.
- merged image is to be made downloadable in mobile app.

Future Scopes

4. Store user profile details on login. -> CloudSQL database
5. Frontend sending the ip address and backend has flexibility to prioritise the data order.