// Copy this file to aws-config.js and fill in your Cognito values
// NEVER commit aws-config.js to git

const awsConfig = {
  Auth: {
    Cognito: {
      userPoolId: 'YOUR_REGION_XXXXXXXXX',
      userPoolClientId: 'your_client_id_here',
      region: 'YOUR_REGION',
      loginWith: { email: true },
      signUpVerificationMethod: 'code',
      userAttributes: {
        email: { required: true },
        name: { required: true }
      },
      passwordFormat: {
        minLength: 8,
        requireLowercase: true,
        requireUppercase: true,
        requireNumbers: true,
        requireSpecialCharacters: false
      }
    }
  }
};

export default awsConfig;
