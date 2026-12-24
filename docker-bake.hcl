target "default" {
  context    = "."
  dockerfile = "Dockerfile"
  tags       = ["122323/expim:latest"]
  platforms  = ["linux/amd64", "linux/arm64"]
}
