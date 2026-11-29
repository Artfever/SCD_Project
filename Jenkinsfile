// Delivery after merge (polling) and nightly. Server setup: platform/jenkins/README.md
pipeline {
  agent any
  options { disableConcurrentBuilds() }
  triggers {
    pollSCM('H/2 * * * *')
    cron('H 2 * * *')
  }
  environment {
    TAG = "${env.GIT_COMMIT.take(7)}"
    REGISTRY = 'localhost:5000'
  }
  stages {
    stage('Build') { steps { sh 'bash scripts/build_images.sh "$TAG"' } }
    stage('Push') { steps { sh 'bash scripts/push_images.sh "$TAG"' } }
    stage('Pull into cluster') { steps { sh 'bash scripts/pull_images.sh "$TAG"' } }
    stage('Deploy') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          script { env.DEPLOY_STARTED = 'true' }
          sh 'bash scripts/deploy.sh "$TAG"'
        }
      }
    }
    stage('Smoke') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'bash scripts/smoke_test.sh && bash scripts/netpol_test.sh'
        }
      }
    }
    stage('Evaluation') {
      when {
        allOf {
          triggeredBy 'TimerTrigger'
          expression { fileExists('k8s/eval-job.yaml') }
        }
      }
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'kubectl apply -n idea-validator -f k8s/eval-job.yaml && bash scripts/check_eval.sh'
        }
      }
    }
  }
  post {
    failure {
      script {
        if (env.DEPLOY_STARTED == 'true') {
          withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
            sh 'bash scripts/rollback.sh'
          }
        } else {
          echo 'Pipeline failed before deployment, nothing was changed'
        }
      }
    }
  }
}
