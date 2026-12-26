# Security

Please report a security problem in private: on GitHub, open the **Security** tab of this
repository and choose **Report a vulnerability**. Do not put it in a public issue.

Say what you found, how to repeat it, and which version it is in. Only the latest release gets fixes.

What matters most here: anything that makes Bawk listen when it should not, type into a password box,
send something off the device, or run a file it should not trust. The speech model is checked against a
fixed SHA-256 before it is used.
